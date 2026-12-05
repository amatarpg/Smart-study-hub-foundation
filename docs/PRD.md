# PRD — Smart Study Hub Foundation (v0.6.0)

> Dokumen kebutuhan produk yang selaras dengan `ERD.md` (struktur data) dan
> `PANDUAN_TEKNIS.md` (arsitektur & operasional). Semua endpoint di bawah berada di bawah
> prefix `/schools/current/` untuk konteks sekolah, kecuali auth dan platform admin.

## 1. Visi & ruang lingkup

Fondasi backend multi-tenan untuk platform ujian/akademik sekolah (SMP, SMA, SMK) di
Indonesia — penulisan ulang dari Smart Study Hub 2.0 (MongoDB) dengan implementasi terbaik:
isolasi tenant di level database, audit menyeluruh, dan alur ujian yang beku (immutable).
Cakupan **saat ini** adalah fondasi + alur ujian end-to-end. Modul lanjutan ada di bagian 8.

## 2. Aktor & peran

| Aktor | Wadah di data | Hak utama |
|---|---|---|
| **Platform admin** | `users.is_platform_admin` | Membuat sekolah, melihat semua tenant |
| **Admin sekolah** | `memberships.role='admin'` | CRUD katalog, orang, penugasan; audit sekolah |
| **Guru** | `role='teacher'` | Soal (MGMP), modul, ujian kelas, penilaian esai |
| **Koordinator MGMP** | `coordination_groups.coordinator_id` | Review soal anggota grupnya |
| **Siswa** | `role='student'` | Melihat/mengerjakan ujian, hasil setelah dirilis |
| **Anonim/SSO** | `external_identities` | Login OIDC dari IdP sekolah |

## 3. Modul & kebutuhan fungsional (kondisi saat ini — semua sudah diimplementasi)

### 3.1 Autentikasi & sesi (`api/routes.py`, `api/sso.py`)
- FR-1 Login email/password (bcrypt), refresh token berotasi satu-pakai (digest SHA-256),
  logout mencabut sesi. Session bersifat revocable (`auth_sessions.revoked_at`).
- FR-2 SSO OIDC: `/auth/sso/start` → IdP → `/auth/sso/callback`; identitas eksternal
  terikat ke `users` via `(issuer, subject)`.
- FR-3 `GET /users/me` mengembalikan user + daftar keanggotaan sekolah; request ke
  endpoint sekolah memakai header konteks sekolah (bind_school).

### 3.2 Manajemen sekolah & keanggotaan (`api/schools.py`)
- FR-4 Platform admin membuat sekolah (kode unik, level SMP/SMA/SMK).
- FR-5 Admin menambah anggota (`POST /memberships`) dengan role admin/teacher/student;
  satu user bisa jadi anggota banyak sekolah dengan role berbeda.

### 3.3 Katalog akademik (`academics/catalog_api.py`, `academics/api.py`)
- FR-6 CRUD tahun ajaran, periode (semester 1/2 + tanggal), mapel (kode unik per
  sekolah + statistik pemakaian), program keahlian (khusus SMK), kelas
  (tingkat sesuai level, jurusan wajib untuk SMK).
- FR-7 Class offering per periode: metadata rombel semester berjalan + wali kelas + ruang.
- FR-8 Penugasan mengajar (guru × mapel × kelas × periode) dengan aturan eligibilitas
  guru dan status aktif; perubahan terkunci konsisten (urutan lock).
- FR-9 Kelompok koordinasi (MGMP) per mapel + tingkat + periode, dengan koordinator dan
  daftar guru anggota.
- FR-10 Periode dapat ditutup; transisi divalidasi. Semua mutasi tercatat di
  `academic_audit` (append-only, siap dibaca admin: `GET /academic-audit`).

### 3.4 Orang: admin sekolah, guru, siswa (`academics/people_api.py`, `student_api.py`)
- FR-11 Registrasi + CRUD + soft delete + **restore** untuk guru dan admin sekolah;
  profil terpisah dari identitas login (`teacher_profiles`, `member_profiles`) — NIP/NUPTK
  18 digit, nomor pegawai unik per sekolah, jenis kepegawaian.
- FR-12 Siswa: registrasi (nomor induk, NISN 10 digit, asal sekolah, tingkat lulus),
  CRUD + soft delete + restore, detail termasuk riwayat enrollment.
- FR-13 Enrollment siswa per periode & kelas dengan state machine
  (active/continued/promoted/repeated/graduated/withdrawn); hanya satu enrollment aktif;
  perpindahan divalidasi admin (kenaikan/tinggal kelas/lulus/mutasi).

### 3.5 Bank soal kolaboratif (`assessments/api.py`)
- FR-14 Guru menyusun soal dalam lingkup MGMP; alur draft → submitted →
  approved/rejected oleh koordinator, dengan catatan review.
- FR-15 Edit konkuren dilindungi revisi optimistis (konflik = 409),privasi soal
  lintas-sekolah dijamin RLS.

### 3.6 Paket ujian & pelaksanaan (`assessments/`, `delivery_api.py`)
- FR-16 Modul ujian (maks 200 butir) milik MGMP; **publish** membuat
  `module_versions` immutable (snapshot JSONB + checksum) — paket tidak pernah berubah
  diam-diam.
- FR-17 Guru membuat ujian kelas dari satu versi modul, terikat penugasan mengajar
  (guru hanya mengujikan mapel yang diampunya di kelas itu), jadwal, durasi 1–360 menit.
- FR-18 Publish ujian membekukan roster dari enrollment aktif (`exam_participants`).
- FR-19 Siswa: daftar ujian, memulai attempt (deadline server-side), autosave jawaban,
  submit manual atau timeout oleh reconciler Celery.
- FR-20 Penilaian otomatis pilihan ganda + koreksi esai oleh guru
  (`PUT /exam-attempts/{id}/essay-grades`); status graded saat esai habis.
- FR-21 Hasil digate: siswa hanya melihat nilai setelah guru merilis
  (`POST /class-exams/{id}/release-results` → `results_released_at`).

### 3.7 Pekerjaan asinkron & real-time (`worker/`, `api/websocket`)
- FR-22 Job asinkron idempoten (`POST /jobs/subject-report`, polling status) via Celery.
- FR-22b Event real-time diantar via transactional outbox → WebSocket hub; retry aman
  karena delivery terekam (`outbox.delivered_at`).
- FR-23 Rate limiting login/operasi sensitif via Redis.

## 4. Alur bisnis utama (end-to-end)

1. **Persiapan semester**: admin buat tahun ajaran → periode → class offering + wali
   kelas → penugasan mengajar → MGMP + koordinator.
2. **Kesiswaan**: input siswa → enrollment aktif di kelas+periode → naik kelas/lulus
   di akhir periode (state transition divalidasi).
3. **Bank soal → ujian**: guru tulis soal → koordinator setujui → modul dirakit →
   publish (versi beku) → guru ujian kelas (dari penugasan) → jadwal → publish
   (roster beku).
4. **Hari ujian**: siswa mulai attempt → autosave → submit/timeout → skor PG otomatis
   → guru koreksi esai → graded → guru rilis hasil → siswa melihat nilai.

## 5. Kebutuhan non-fungsional (terpasang, diverifikasi test suite)

- **Isolasi tenant**: RLS `FORCE` + composite FK; test `test_rls_composite_fks_and_immutable_records`.
- **Integritas konkurensi**: revisi optimistis, unique partial index, urutan lock
  (test `test_concurrent_*`).
- **Keamanan**: bcrypt, token digest, rate limit, redaksi kredensial log, headers aman
  (lihat `docs/security.md`, `SECURITY_FIXES_0_3_1.md`).
- **Operasional**: migrasi Alembic terpisah dari deploy, backup Restic teruji
  (`BACKUP_DAN_RESTORE.md`), monitoring (`compose.monitoring.yaml`, `operations.md`).

## 6. Definisi selesai (DoD) per fitur baru

Fitur dianggap selesai hanya jika: (1) migrasi + model mengikuti pola ERD bagian 3;
(2) endpoint tervalidasi schema Pydantic; (3) audit event dicatat; (4) test suka-duka
konkuren + tenant isolation lulus; (5) dokumen ERD/PRD diperbarui.

## 7. Gap terhadap SSH 2.0 (disetujui sebagai arah pengembangan)

**Keputusan skoping (2026-11-24):** tidak ada fitur SSH 2.0 yang dibuang — semuanya
akan dibawa ke SSHF secara bertahap. Urutannya ditentukan kebutuhan, bukan kemudahan.

1. **LMS/konten** — master course, fork guru, lessons/pages, media, progress siswa.
   **Prioritas #1** setelah fondasi ujian (keputusan pemilik produk, 2026-11-24).
2. **Analytics** — dashboard nilai, tren, penguasaan mapel, perbandingan kelas
   (datanya sudah ada di `exam_attempts`/`grading`). Angka yang diprioritaskan
   diputuskan saat modul dimulai.
3. **Jadwal/roster mingguan, absensi harian, rapor & KKM, e-rapot PDF.**
4. **Notifikasi pengguna** (email/push), e-mail verifikasi, reset password self-service.
5. **Keuangan/tagihan SPP**, perpustakaan, PPDB online (jauh di belakang).

## 8. Urutan pengembangan yang disepakati

Modul berikutnya setelah fondasi ujian: **LMS/konten** (keputusan pemilik produk,
2026-11-24). Sebelum dikode, modul ini wajib diturunkan menjadi: PRD bagian 3 baru
(FR-LMS-...), tambahan ERD (tabel baru mengikuti pola bagian 3 di `ERD.md`:
composite FK, revision, CHECK state machine, audit), dan sebuah vertical slice
end-to-end. Keputusan lain yang sudah final:

- Skema keanggotaan **tetap seperti sekarang**: satu akun user boleh punya beberapa
  `memberships` lintas sekolah dengan role berbeda; tidak ada batasan kombinasi role.
- Dokumen PRD/ERD dan dokumen pengembangan berikutnya ditulis dalam **Bahasa Indonesia**.
- Semua fitur SSH 2.0 in-scope; tidak ada yang out-of-scope permanen.
