// Disable weekend for the simple text date input:
// We apply validation on submit, and add a tiny helper for user.
document.addEventListener('DOMContentLoaded', () => {
  const tanggal = document.getElementById('tanggal');
  if (tanggal) {
    tanggal.addEventListener('change', () => {
      const v = tanggal.value; // mm/dd/yyyy
      const dt = new Date(v);
      if (!isNaN(dt.getTime())) {
        const day = dt.getDay(); // 0=Sun ... 6=Sat
        if (day === 0 || day === 6) {
          alert('Tidak bisa booking hari Sabtu/Minggu.');
          tanggal.value = '';
          tanggal.focus();
        }
      }
    });
  }
});
