import os
from datetime import datetime, date, time
from io import BytesIO
from flask import (
    Flask, render_template, request, redirect, url_for, flash, send_file
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, login_user, login_required, logout_user,
    current_user, UserMixin
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import text, or_, and_

# ====== PDF ======
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader

# -----------------------------------------------------------------------------
# CONFIG
# -----------------------------------------------------------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = os.getenv("SECRET_KEY", "dev-secret")

# DB (SQLite lokal)
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///bookings.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Uploads
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR
ALLOWED_EXTS = {"jpg", "jpeg", "png", "webp", "pdf"}

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

# -----------------------------------------------------------------------------
# DATA MASTER: Sekretariat & Bidang
# -----------------------------------------------------------------------------
DEPT_GROUPS = {
    "Sekretariat": [
        "Sekretariat - Keuangan",
        "Sekretariat - Bagian Umum",
        "Sekretariat - Perencanaan, Evaluasi & Pelaporan",
    ],
    "Bidang": [
        "Bidang PPEPD",
        "Bidang PPM",
        "Bidang PPIK",
        "Bidang PSDA",
        "Bidang RIDA",
    ],
}
DEPARTMENTS_FLAT = ["-"] + [x for g in DEPT_GROUPS.values() for x in g]


def normalize_department(dep: str) -> str:
    dep = (dep or "").strip()
    return dep if dep in DEPARTMENTS_FLAT else "-"


# -----------------------------------------------------------------------------
# MODEL
# -----------------------------------------------------------------------------
class User(UserMixin, db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    role = db.Column(db.String(20), default="user", nullable=False)  # master|admin|kasubag|user
    department = db.Column(db.String(120), default="-", nullable=False)
    is_approver = db.Column(db.Boolean, default=False, nullable=False)  # true untuk kasubag

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def set_password(self, raw): self.password_hash = generate_password_hash(raw)
    def check_password(self, raw): return check_password_hash(self.password_hash, raw)


class Booking(db.Model):
    __tablename__ = "booking"
    id = db.Column(db.Integer, primary_key=True)

    tanggal = db.Column(db.Date, nullable=False)
    room = db.Column(db.String(50), nullable=False)  # Ruang Rapat 1 / Ruang Rapat 2
    mulai = db.Column(db.Time, nullable=False)
    selesai = db.Column(db.Time, nullable=False)

    nama = db.Column(db.String(120), nullable=False)
    department = db.Column(db.String(120), default="-", nullable=False)
    keperluan = db.Column(db.String(255), default="-", nullable=False)
    catatan = db.Column(db.Text, default="-", nullable=False)

    status = db.Column(db.String(20), default="pending", nullable=False)  # pending|approved|cancelled

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    approver_id = db.Column(db.Integer, db.ForeignKey("user.id"))

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Nota Dinas (wajib saat booking)
    nd_file = db.Column(db.String(255))        # simpan path file ND (img/pdf)
    nd_number = db.Column(db.String(50))       # opsional: diisi saat approve
    nd_date = db.Column(db.Date)               # opsional: diisi saat approve

    user = db.relationship("User", foreign_keys=[user_id])
    approver = db.relationship("User", foreign_keys=[approver_id])


def ensure_columns():
    # patch tabel lama kalau upgrade
    cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(user)")).fetchall()]
    if "role" not in cols:
        db.session.execute(text("ALTER TABLE user ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'user'"))
    if "department" not in cols:
        db.session.execute(text("ALTER TABLE user ADD COLUMN department VARCHAR(120) NOT NULL DEFAULT '-'"))
    if "is_approver" not in cols:
        db.session.execute(text("ALTER TABLE user ADD COLUMN is_approver BOOLEAN NOT NULL DEFAULT 0"))
    if "created_at" not in cols:
        db.session.execute(text("ALTER TABLE user ADD COLUMN created_at DATETIME"))

    cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(booking)")).fetchall()]
    if "status" not in cols:
        db.session.execute(text("ALTER TABLE booking ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'pending'"))
    if "department" not in cols:
        db.session.execute(text("ALTER TABLE booking ADD COLUMN department VARCHAR(120) NOT NULL DEFAULT '-'"))
    if "nd_file" not in cols:
        db.session.execute(text("ALTER TABLE booking ADD COLUMN nd_file VARCHAR(255)"))
    if "nd_number" not in cols:
        db.session.execute(text("ALTER TABLE booking ADD COLUMN nd_number VARCHAR(50)"))
    if "nd_date" not in cols:
        db.session.execute(text("ALTER TABLE booking ADD COLUMN nd_date DATE"))
    if "created_at" not in cols:
        db.session.execute(text("ALTER TABLE booking ADD COLUMN created_at DATETIME"))

    db.session.commit()


with app.app_context():
    db.create_all()
    try:
        ensure_columns()
    except Exception as e:
        print("ensure_columns warning:", e)


# -----------------------------------------------------------------------------
# LOGIN UTILS
# -----------------------------------------------------------------------------
@login_manager.user_loader
def load_user(uid):
    return db.session.get(User, int(uid))


def require_roles(*roles):
    from functools import wraps
    def wrap(fn):
        @wraps(fn)
        def inner(*a, **kw):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if current_user.role not in roles:
                flash("Tidak punya hak akses.", "warning")
                return redirect(url_for("index"))
            return fn(*a, **kw)
        return inner
    return wrap


def is_weekend(d: date) -> bool:
    # Senin=0 ... Minggu=6 / weekend: 5,6
    return d.weekday() >= 5


def save_upload(f):
    """Simpan file upload Nota Dinas."""
    if not f or f.filename.strip() == "":
        return None
    fn = secure_filename(f.filename)
    ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else ""
    if ext not in ALLOWED_EXTS:
        return None
    dest = os.path.join(UPLOAD_DIR, f"{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}_{fn}")
    f.save(dest)
    return dest


# -----------------------------------------------------------------------------
# AUTH
# -----------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    # Bootstrap akun master default
    if not User.query.filter_by(email="master@local").first():
        u = User(name="ADMIN Master", email="master@local", role="master",
                 department="-", is_approver=False)
        u.set_password("Master123!")
        db.session.add(u)
        db.session.commit()

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "")
        u = User.query.filter_by(email=email).first()
        if u and u.check_password(pw):
            login_user(u)
            return redirect(url_for("index"))
        flash("Email/Password salah.", "danger")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


# -----------------------------------------------------------------------------
# DASHBOARD / BOOKING
# -----------------------------------------------------------------------------
def hhmm_to_time(hh: str, mm: str) -> time:
    return time(int(hh), int(mm))


@app.route("/", methods=["GET", "POST"])
@login_required
def index():
    # === POST: Create Booking ===
    if request.method == "POST":
        # Validasi tanggal
        try:
            tgl = datetime.strptime(request.form.get("tanggal"), "%Y-%m-%d").date()
        except Exception:
            flash("Tanggal tidak valid", "warning")
            return redirect(url_for("index"))

        if is_weekend(tgl):
            flash("Sabtu–Minggu tidak dapat dipilih.", "warning")
            return redirect(url_for("index"))

        room = request.form.get("room") or "Ruang Rapat 1"
        mulai = hhmm_to_time(request.form.get("mulai_h"), request.form.get("mulai_m"))
        selesai = hhmm_to_time(request.form.get("selesai_h"), request.form.get("selesai_m"))
        if selesai <= mulai:
            flash("Jam selesai harus sesudah jam mulai.", "warning")
            return redirect(url_for("index"))

        nama = request.form.get("nama") or current_user.name
        dept = normalize_department(request.form.get("department"))
        kep = (request.form.get("keperluan") or "-").strip()
        cat = (request.form.get("catatan") or "-").strip()

        # Upload ND wajib
        nd_file_obj = request.files.get("nd_file")
        if not nd_file_obj or nd_file_obj.filename.strip() == "":
            flash("Unggah Nota Dinas wajib.", "danger")
            return redirect(url_for("index"))
        saved_path = save_upload(nd_file_obj)
        if not saved_path:
            flash("Format ND tidak didukung. (jpg/jpeg/png/webp/pdf)", "danger")
            return redirect(url_for("index"))

        # Cek tabrakan jadwal
        conflict = Booking.query.filter(
            Booking.tanggal == tgl,
            Booking.room == room,
            Booking.status != "cancelled",
            or_(
                and_(Booking.mulai <= mulai, Booking.selesai > mulai),
                and_(Booking.mulai < selesai, Booking.selesai >= selesai),
                and_(Booking.mulai >= mulai, Booking.selesai <= selesai),
            )
        ).first()
        if conflict:
            flash("Bentrok dengan jadwal lain.", "danger")
            return redirect(url_for("index"))

        b = Booking(
            tanggal=tgl, room=room, mulai=mulai, selesai=selesai,
            nama=nama, department=dept, keperluan=kep, catatan=cat,
            status="pending", user_id=current_user.id, nd_file=saved_path
        )
        db.session.add(b)
        db.session.commit()
        flash("Permohonan tersimpan.", "success")
        return redirect(url_for("index"))

    # === GET: Data jadwal hari ini/param ===
    tgl_str = request.args.get("d")
    if tgl_str:
        try:
            tgl_view = datetime.strptime(tgl_str, "%Y-%m-%d").date()
        except Exception:
            tgl_view = date.today()
    else:
        tgl_view = date.today()

    jadwal = Booking.query.filter(Booking.tanggal == tgl_view).order_by(Booking.mulai).all()

    hours = [f"{h:02d}" for h in range(8, 19)]  # 08-18
    minutes = [f"{m:02d}" for m in range(0, 60, 5)]

    return render_template(
        "index.html",
        tgl_view=tgl_view,
        jadwal=jadwal,
        rooms=["Ruang Rapat 1", "Ruang Rapat 2"],
        hours=hours,
        minutes=minutes,
        DEPT_GROUPS=DEPT_GROUPS,
        DEPARTMENTS_FLAT=DEPARTMENTS_FLAT
    )


@app.route("/cancel/<int:bid>", methods=["POST"])
@login_required
def cancel_booking(bid):
    b = db.session.get(Booking, bid)
    if not b:
        flash("Data tidak ditemukan", "warning")
        return redirect(url_for("index"))
    if b.user_id != current_user.id and current_user.role not in ("admin", "master"):
        flash("Tidak boleh membatalkan booking ini.", "warning")
        return redirect(url_for("index", d=b.tanggal.isoformat()))
    b.status = "cancelled"
    db.session.commit()
    flash("Booking dibatalkan.", "info")
    return redirect(url_for("index", d=b.tanggal.isoformat()))


@app.route("/delete/<int:bid>", methods=["POST"])
@login_required
def delete_booking(bid):
    b = db.session.get(Booking, bid)
    if not b:
        flash("Data tidak ditemukan", "warning")
        return redirect(url_for("index"))
    if current_user.role not in ("admin", "master") and not (b.user_id == current_user.id and b.status == "cancelled"):
        flash("Tidak boleh menghapus booking ini.", "warning")
        return redirect(url_for("index", d=b.tanggal.isoformat()))
    # Hapus file ND
    if b.nd_file and os.path.exists(b.nd_file):
        try:
            os.remove(b.nd_file)
        except Exception:
            pass
    db.session.delete(b)
    db.session.commit()
    flash("Booking dihapus.", "info")
    return redirect(url_for("index", d=(b.tanggal if b else date.today()).isoformat()))


# -----------------------------------------------------------------------------
# APPROVAL (KASUBAG)
# -----------------------------------------------------------------------------
@app.route("/approve/<int:bid>", methods=["GET", "POST"])
@login_required
@require_roles("kasubag", "master")
def approve_booking(bid):
    b = db.session.get(Booking, bid)
    if not b:
        flash("Data tidak ditemukan", "warning")
        return redirect(url_for("index"))

    if request.method == "POST":
        b.nd_number = request.form.get("nd_number", "").strip() or None
        nd_date_str = request.form.get("nd_date")
        b.nd_date = datetime.strptime(nd_date_str, "%Y-%m-%d").date() if nd_date_str else None
        b.approver_id = current_user.id
        b.status = "approved"
        db.session.commit()
        flash("Booking disetujui.", "success")
        return redirect(url_for("index", d=b.tanggal.isoformat()))

    return render_template("approve.html", b=b)


# -----------------------------------------------------------------------------
# PDF TICKET
# -----------------------------------------------------------------------------
def _draw_header_with_logo(c: canvas.Canvas, title: str):
    width, height = A4
    # Logo di kiri atas
    logo_path = os.path.join(app.static_folder, "logo.png")
    if os.path.exists(logo_path):
        img = ImageReader(logo_path)
        c.drawImage(img, 30, height - 80, width=50, preserveAspectRatio=True, mask='auto')
    c.setFont("Helvetica-Bold", 14)
    c.drawString(90, height - 50, "Badan Perencanaan Pembangunan")
    c.drawString(90, height - 66, "Riset & Inovasi Daerah - Pemkab Serang")

    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(width/2, height - 110, title)
    c.line(30, height - 120, width - 30, height - 120)


@app.route("/pdf/<int:bid>")
@login_required
def booking_pdf(bid):
    b = db.session.get(Booking, bid)
    if not b:
        flash("Data tidak ditemukan", "warning")
        return redirect(url_for("index"))

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    _draw_header_with_logo(c, "Tiket Booking Ruang Rapat")

    y = height - 160
    c.setFont("Helvetica", 11)
    items = [
        ("Tanggal", b.tanggal.strftime("%d %b %Y")),
        ("Waktu", f"{b.mulai.strftime('%H:%M')} – {b.selesai.strftime('%H:%M')}"),
        ("Ruangan", b.room),
        ("Nama", b.nama),
        ("Bagian", b.department),
        ("Keperluan", b.keperluan),
        ("Status", b.status.upper()),
        ("No. ND", b.nd_number or "-"),
        ("Tanggal ND", b.nd_date.strftime("%d %b %Y") if b.nd_date else "-")
    ]
    for k, v in items:
        c.drawString(50, y, f"{k}")
        c.drawString(160, y, f": {v}")
        y -= 18

    c.showPage()
    c.save()
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=f"tiket_{b.id}.pdf")


# -----------------------------------------------------------------------------
# MASTER: USER MANAGEMENT
# -----------------------------------------------------------------------------
@app.route("/users", methods=["GET", "POST"])
@login_required
@require_roles("master")
def users():
    if request.method == "POST":
        name = request.form.get("name", "").strip() or "User"
        email = request.form.get("email", "").strip().lower()
        role = request.form.get("role", "user")
        dept = normalize_department(request.form.get("department"))
        pw = request.form.get("password") or "User123!"

        if User.query.filter_by(email=email).first():
            flash("Email sudah digunakan", "warning")
            return redirect(url_for("users"))

        u = User(name=name, email=email, role=role, department=dept, is_approver=(role == "kasubag"))
        u.set_password(pw)
        db.session.add(u)
        db.session.commit()
        flash("User ditambahkan", "success")
        return redirect(url_for("users"))

    all_users = User.query.order_by(User.created_at.desc()).all()
    return render_template("users.html", users=all_users,
                           DEPT_GROUPS=DEPT_GROUPS, DEPARTMENTS_FLAT=DEPARTMENTS_FLAT)


@app.route("/users/<int:uid>/delete", methods=["POST"])
@login_required
@require_roles("master")
def delete_user(uid):
    u = db.session.get(User, uid)
    if not u:
        flash("User tidak ditemukan", "warning")
        return redirect(url_for("users"))
    if u.email == "master@local":
        flash("Akun master default tidak boleh dihapus.", "warning")
        return redirect(url_for("users"))
    db.session.delete(u)
    db.session.commit()
    flash("User dihapus.", "info")
    return redirect(url_for("users"))


# -----------------------------------------------------------------------------
# RUN
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    os.makedirs("templates", exist_ok=True)
    os.makedirs("static", exist_ok=True)
    app.run(debug=True, host="0.0.0.0", port=5000)
