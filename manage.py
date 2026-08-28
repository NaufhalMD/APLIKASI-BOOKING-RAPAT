# manage.py
# ---------------------------------------------------------------------
# CLI manajemen akun & database untuk aplikasi Booking Rapat (lokal).
# Tidak membutuhkan users.py — semua import langsung dari app.py
# ---------------------------------------------------------------------

import sys
import click
from getpass import getpass

try:
    # pastikan app.py memuat app, db, User, dan (opsional) ensure_columns
    from app import app, db, User  # type: ignore
    try:
        from app import ensure_columns  # type: ignore
    except Exception:
        ensure_columns = None
except Exception as e:
    print("Gagal mengimpor dari app.py. Pastikan file app.py ada dan berisi app, db, dan User.")
    print(e)
    sys.exit(1)


# ---------- Helper ----------
def _prompt_password():
    while True:
        p1 = getpass("Password: ")
        p2 = getpass("Ulangi Password: ")
        if p1 != p2:
            print("Password tidak sama, coba lagi.\n")
            continue
        if len(p1) < 6:
            print("Password minimal 6 karakter.\n")
            continue
        return p1


def _commit(obj=None):
    if obj:
        db.session.add(obj)
    db.session.commit()


def _print_ok(msg):
    click.secho(msg, fg="green")


def _print_warn(msg):
    click.secho(msg, fg="yellow")


def _print_err(msg):
    click.secho(msg, fg="red")


# ---------- CLI Root ----------
@click.group(help="Manajemen database & akun (lokal)")
def cli():
    pass


# ---------- DB ----------
@cli.command("initdb", help="Buat tabel jika belum ada (SQLite lokal).")
def initdb():
    with app.app_context():
        db.create_all()
        if ensure_columns:
            try:
                ensure_columns()
            except Exception as e:
                _print_warn(f"ensure_columns warning: {e}")
        _print_ok("DB OK — tabel siap.")


# ---------- USERS ----------
@cli.command("list-users", help="Tampilkan semua pengguna.")
def list_users():
    with app.app_context():
        users = User.query.order_by(User.id.asc()).all()
        if not users:
            _print_warn("Belum ada user.")
            return
        click.echo(f"{'ID':<4} {'Nama':<20} {'Email':<28} {'Role':<10} {'Bagian':<35} {'Approver':<9}")
        click.echo("-" * 115)
        for u in users:
            bagian = getattr(u, "department", "-") or "-"
            role = getattr(u, "role", "user")
            is_approver = "Ya" if getattr(u, "is_approver", False) else "Tidak"
            click.echo(f"{u.id:<4} {u.name:<20} {u.email:<28} {role:<10} {bagian:<35} {is_approver:<9}")


@cli.command("create-master", help="Buat Master Admin (role=master).")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
def create_master(name, email):
    with app.app_context():
        if User.query.filter_by(email=email).first():
            _print_err("Email sudah terdaftar.")
            return
        pwd = _prompt_password()
        u = User(name=name, email=email, role="master", department="-", is_approver=False)
        u.set_password(pwd)
        _commit(u)
        _print_ok(f"Master Admin dibuat: {email}")


@cli.command("create-kasubag", help="Buat Kasubag Umum (approver).")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.option("--department", default="Sekretariat - Bagian Umum", show_default=True)
def create_kasubag(name, email, department):
    with app.app_context():
        if User.query.filter_by(email=email).first():
            _print_err("Email sudah terdaftar.")
            return
        pwd = _prompt_password()
        u = User(name=name, email=email, role="kasubag", department=department, is_approver=True)
        u.set_password(pwd)
        _commit(u)
        _print_ok(f"Kasubag/Approver dibuat: {email} (bagian: {department})")


@cli.command("create-admin", help="Buat Admin Bagian (role=admin).")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.option("--department", prompt=True, help="Contoh: 'Bidang PPM' atau 'Sekretariat - Keuangan'")
def create_admin(name, email, department):
    with app.app_context():
        if User.query.filter_by(email=email).first():
            _print_err("Email sudah terdaftar.")
            return
        pwd = _prompt_password()
        u = User(name=name, email=email, role="admin", department=department, is_approver=False)
        u.set_password(pwd)
        _commit(u)
        _print_ok(f"Admin dibuat: {email} (bagian: {department})")


@cli.command("create-user", help="Buat User biasa (role=user).")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.option("--department", default="-", show_default=True)
def create_user(name, email, department):
    with app.app_context():
        if User.query.filter_by(email=email).first():
            _print_err("Email sudah terdaftar.")
            return
        pwd = _prompt_password()
        u = User(name=name, email=email, role="user", department=department, is_approver=False)
        u.set_password(pwd)
        _commit(u)
        _print_ok(f"User dibuat: {email} (bagian: {department})")


@cli.command("set-role", help="Ubah role user (user|admin|kasubag|master).")
@click.option("--email", prompt=True)
@click.option("--role", prompt=True, type=click.Choice(["user", "admin", "kasubag", "master"]))
def set_role(email, role):
    with app.app_context():
        u = User.query.filter_by(email=email).first()
        if not u:
            _print_err("User tidak ditemukan.")
            return
        u.role = role
        # Kasubag otomatis jadi approver, lainnya tidak
        u.is_approver = True if role == "kasubag" else False
        _commit(u)
        _print_ok(f"Role {email} diubah menjadi {role}.")


@cli.command("set-approver", help="Set/Unset user sebagai approver (Kasubag).")
@click.option("--email", prompt=True)
@click.option("--yes", "flag", flag_value=True, default=None, help="Jadikan approver")
@click.option("--no", "flag", flag_value=False, help="Cabut approver")
def set_approver(email, flag):
    with app.app_context():
        u = User.query.filter_by(email=email).first()
        if not u:
            _print_err("User tidak ditemukan.")
            return
        if flag is None:
            _print_warn("Gunakan --yes atau --no")
            return
        u.is_approver = bool(flag)
        if flag and u.role == "user":
            u.role = "kasubag"
        _commit(u)
        _print_ok(f"Approver untuk {email} -> {u.is_approver} (role: {u.role})")


@cli.command("reset-password", help="Reset password user.")
@click.option("--email", prompt=True)
def reset_password(email):
    with app.app_context():
        u = User.query.filter_by(email=email).first()
        if not u:
            _print_err("User tidak ditemukan.")
            return
        pwd = _prompt_password()
        u.set_password(pwd)
        _commit(u)
        _print_ok(f"Password {email} telah direset.")


@cli.command("delete-user", help="Hapus user berdasarkan email.")
@click.option("--email", prompt=True)
def delete_user(email):
    with app.app_context():
        u = User.query.filter_by(email=email).first()
        if not u:
            _print_err("User tidak ditemukan.")
            return
        db.session.delete(u)
        db.session.commit()
        _print_ok(f"User {email} dihapus.")


if __name__ == "__main__":
    cli()
