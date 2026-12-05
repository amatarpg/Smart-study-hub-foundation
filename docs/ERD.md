# ERD — Smart Study Hub Foundation (v0.6.0)

> Dokumen ini digenerate dari definisi model SQLAlchemy di `src/studyhub/` (sumber kebenaran
> kode), bukan gambar sekali jadi. Setiap perubahan model **wajib** memperbarui dokumen ini
> di commit yang sama. Basis data: PostgreSQL 16, semua PK berupa `UUID` (kecuali yang
> dinyatakan lain), semua timestamp memakai `timestamptz`.

## 1. Gambaran umum

- **Multi-tenan**: satu baris di `schools` = satu sekolah (tenant). Hampir semua tabel
  domain memakai pola *composite FK* `(school_id, ...)` — bukan hanya `school_id` — agar
  FK sekaligus membuktikan bahwa baris yang dirujuk berada di tenant yang sama.
- **Isolasi tenant** ditegakkan dua lapis: composite FK di level skema + Row Level
  Security PostgreSQL (`FORCE ROW LEVEL SECURITY`) yang di-set per koneksi
  (`apply_tenant_context` di `src/studyhub/infrastructure/database.py`).
- **Tiga tabel lintas domain** (bukan milik satu modul): `jobs` (task asinkron),
  `outbox` (transactional outbox untuk event WebSocket), `academic_audit` (jejak audit
  append-only).

## 2. Diagram relasi (Mermaid)

```mermaid
erDiagram
    %% ===== Identitas & autentikasi =====
    users ||--o{ memberships : "punya peran di sekolah"
    schools ||--o{ memberships : "memiliki anggota"
    users ||--o{ external_identities : "login OIDC/SSO"
    users ||--o{ auth_sessions : "membuka sesi"
    auth_sessions ||--o{ refresh_tokens : "menerbitkan token"
    memberships ||--o| member_profiles : "biodata lokal (school_id,user_id)"
    memberships ||--o| teacher_profiles : "data guru (school_id,user_id)"
    memberships ||--o| student_profiles : "data siswa (school_id,user_id)"

    %% ===== Katalog akademik =====
    schools ||--o{ subjects : ""
    schools ||--o{ expertise_programs : "khusus SMK"
    schools ||--o{ school_classes : ""
    expertise_programs |o--o{ school_classes : "jurusan (opsional)"
    schools ||--o{ academic_years : ""
    academic_years ||--o{ academic_periods : "semester 1/2"
    schools ||--o{ academic_periods : ""
    academic_periods ||--o{ class_offerings : ""
    school_classes ||--o{ class_offerings : ""
    memberships |o--o{ class_offerings : "wali kelas"
    academic_periods ||--o{ teaching_assignments : ""
    school_classes ||--o{ teaching_assignments : ""
    subjects ||--o{ teaching_assignments : ""
    memberships ||--o{ teaching_assignments : "guru pengajar"
    academic_periods ||--o{ coordination_groups : ""
    subjects ||--o{ coordination_groups : ""
    memberships |o--o{ coordination_groups : "koordinator"

    %% ===== Siswa & enrollmen =====
    academic_periods ||--o{ student_enrollments : ""
    school_classes ||--o{ student_enrollments : ""
    student_profiles ||--o{ student_enrollments : ""

    %% ===== Bank soal & paket ujian =====
    coordination_groups ||--o{ questions : "bank soal per MGMP"
    memberships ||--o{ questions : "penyusun soal"
    coordination_groups ||--o{ exam_modules : ""
    exam_modules ||--o{ module_versions : "snapshot immutable"
    memberships ||--o{ module_versions : "publisher"
    module_versions ||--o{ class_exams : "paket dipakai ujian"
    teaching_assignments ||--o{ class_exams : "guru pembuat"
    memberships ||--o{ class_exams : "created_by"

    %% ===== Pelaksanaan ujian =====
    class_exams ||--o{ exam_participants : "roster beku"
    student_enrollments ||--o{ exam_participants : "harus aktif di kelas"
    exam_participants ||--o| exam_attempts : "maks 1 attempt"

    %% ===== Infrastruktur =====
    memberships ||--o{ jobs : "pemilik job"
    schools ||--o{ outbox : ""
    schools ||--o{ academic_audit : ""
    memberships ||--o{ academic_audit : "aktor"

    users {
        uuid id PK
        string email UK "maks 254, unik global"
        string full_name
        string password_hash UK "null jika hanya SSO"
        boolean is_platform_admin
        boolean is_active
        timestamptz created_at
    }
    schools {
        uuid id PK
        string code UK "maks 24, unik global"
        string name
        string level "SMP | SMA | SMK"
        boolean is_active
    }
    memberships {
        uuid school_id PK,FK
        uuid user_id PK,FK
        string role "admin | teacher | student"
        boolean is_active
        int revision "optimistic locking, > 0"
    }
    external_identities {
        string issuer PK "URL issuer OIDC"
        string subject PK "sub claim"
        uuid user_id FK
    }
    auth_sessions {
        uuid id PK
        uuid user_id FK
        timestamptz expires_at "terindeks"
        timestamptz revoked_at UK
    }
    refresh_tokens {
        string digest PK "SHA-256, token tidak pernah disimpan mentah"
        uuid session_id FK
        timestamptz used_at UK "rotasi satu pakai"
    }
    subjects {
        uuid id PK
        uuid school_id FK
        string code "unik per sekolah"
        string name
        string description UK
        timestamptz created_at
    }
    expertise_programs {
        uuid id PK
        uuid school_id FK "composite dgn school_level"
        string school_level "harus 'SMK'"
        string code "unik per sekolah"
        string name
        string description UK
        int revision
    }
    school_classes {
        uuid id PK
        uuid school_id FK "FK komposit"
        string school_level
        string name "unik per sekolah"
        int grade_level "SMP 7-9, SMA 10-12, SMK 10-13"
        uuid program_id UK "wajib NULL utk SMP/SMA"
        int revision
    }
    academic_years {
        uuid id PK
        uuid school_id FK
        int year_start "2000-2200, unik per sekolah"
        string description UK
        int revision
    }
    academic_periods {
        uuid id PK
        uuid school_id FK "FK komposit"
        int year_start FK "composite dgn school_id"
        int semester "1 atau 2"
        date starts_on
        date ends_on ">= starts_on"
        string status "open | closed"
        int revision
    }
    class_offerings {
        uuid id PK
        uuid school_id FK
        uuid period_id FK "FK komposit"
        uuid class_id FK "FK komposit"
        uuid homeroom_teacher_id UK "composite ke memberships"
        string room UK
        int revision
    }
    teaching_assignments {
        uuid id PK
        uuid school_id FK
        uuid period_id FK "FK komposit"
        uuid class_id FK "FK komposit"
        uuid subject_id FK "FK komposit"
        uuid teacher_id FK "composite ke memberships"
        boolean is_active
    }
    coordination_groups {
        uuid id PK
        uuid school_id FK "FK komposit"
        uuid period_id FK "FK komposit"
        uuid subject_id FK "FK komposit"
        string school_level FK "composite dgn school_id"
        int grade_level "sesuai level sekolah"
        uuid coordinator_id UK "composite ke memberships"
        int revision
    }
    member_profiles {
        uuid id PK
        uuid school_id FK
        uuid user_id FK "unik per sekolah"
        string full_name
        string gender UK "male | female"
        date birth_date UK
        string birth_place UK
        string phone_number UK
        string address UK
    }
    teacher_profiles {
        uuid id PK
        uuid school_id FK
        uuid user_id FK "unik per sekolah"
        string employee_number UK "unik per sekolah"
        string nip UK "18 digit, unik per sekolah"
        string employment_type UK "permanent | contract | honorary"
        string qualification UK
        date joined_on UK
    }
    student_profiles {
        uuid id PK
        uuid school_id FK "FK komposit"
        uuid user_id FK "unik per sekolah"
        string student_number UK "unik per sekolah"
        string nisn UK "10 digit, unik per sekolah"
        date admitted_on UK
        string previous_school UK
        string school_level FK "composite dgn school_id"
        int graduation_grade "9 | 12 | 13 sesuai level"
        string status "active | graduated | withdrawn"
        date graduated_on UK "wajib saat graduated"
    }
    student_enrollments {
        uuid id PK
        uuid school_id FK
        uuid student_id FK "composite ke student_profiles"
        uuid period_id FK "FK komposit"
        uuid class_id FK "FK komposit"
        string state "active | continued | promoted | repeated | graduated | withdrawn"
        int revision
        date ended_on UK "wajib saat tidak aktif"
        timestamptz created_at
    }
    questions {
        uuid id PK
        uuid school_id FK "FK komposit"
        uuid group_id FK "MGMP pemilik bank soal"
        uuid author_id FK "composite ke memberships"
        jsonb content "objek, lihat PRD bagian bank soal"
        int revision
        string status "draft | submitted | approved | rejected"
        string review_note UK
    }
    exam_modules {
        uuid id PK
        uuid school_id FK "FK komposit"
        uuid group_id FK "FK komposit"
        string title
        jsonb items "array, maks 200 butir"
        int revision
        int published_count ">= 0"
    }
    module_versions {
        uuid id PK
        uuid school_id FK
        uuid module_id FK "composite dgn group_id"
        uuid group_id FK
        int version "unik per modul, > 0"
        jsonb snapshot "salinan beku items"
        string checksum "SHA-256 utk integritas"
        uuid published_by FK "composite ke memberships"
        timestamptz published_at
    }
    class_exams {
        uuid id PK
        uuid school_id FK
        uuid module_version_id FK "unik per kelas"
        uuid assignment_id FK "FK komposit (harus match class+period)"
        uuid class_id FK
        uuid created_by FK "composite ke memberships"
        uuid period_id FK
        timestamptz starts_at
        timestamptz ends_at "> starts_at"
        int duration_minutes "1-360, default 60"
        string state "draft | published"
        int revision
        timestamptz results_released_at UK "gerbang rilis hasil"
    }
    exam_participants {
        uuid id PK
        uuid school_id FK
        uuid exam_id FK "composite dgn class_id+period_id"
        uuid student_id "unik per exam"
        uuid enrollment_id FK "enrollment aktif di kelas+period"
        uuid period_id
        uuid class_id
    }
    exam_attempts {
        uuid id PK
        uuid school_id FK "FK komposit"
        uuid participant_id FK "UNIK: maks 1 attempt"
        timestamptz started_at
        timestamptz deadline_at "> started_at"
        timestamptz submitted_at UK
        string submitted_reason UK "manual | timeout"
        string status "in_progress | submitted | graded"
        int revision
        jsonb answers "objek, autosave"
        jsonb grading "objek, hasil koreksi"
        int total_points "> 0"
        numeric_8_2 score UK "0..total_points"
        int pending_essays "0 saat graded"
    }
    jobs {
        uuid id PK
        uuid school_id FK "composite ke memberships"
        uuid owner_id FK
        string idempotency_key "unik per (school,owner)"
        string status "pending | completed"
        jsonb result UK
        timestamptz created_at
        timestamptz completed_at UK
    }
    outbox {
        uuid id PK
        uuid school_id FK
        string kind
        jsonb payload
        int attempts
        timestamptz created_at
        timestamptz available_at
        timestamptz delivered_at UK
    }
    academic_audit {
        uuid id PK
        uuid school_id FK
        uuid actor_id FK "composite ke memberships"
        string action
        uuid resource_id
        jsonb details
        timestamptz created_at "append-only, tidak pernah diubah"
    }
```

## 3. Pola desain yang dipakai di seluruh skema

| Pola | Where | Tujuan |
|---|---|---|
| **Composite FK** `(school_id, <kolom_lain>)` → tabel rujukan yang juga menyimpan `school_id` | hampir semua tabel domain | FK sekaligus membuktikan baris rujukan satu tenant; tidak mungkin FK lintas sekolah |
| **Composite FK ke `memberships`** `(school_id, user_id)` | wali kelas, guru pengajar, koordinator, author, publisher, aktor audit, owner job | menjamin orang itu **anggota sekolah yang sama**, bukan sekadar user mana pun |
| **Unique `(id, school_id)`** | tabel yang FK-nya composite | prasyarat teknis agar composite FK dari tabel lain bisa merujuk |
| **Revisi optimistis** kolom `revision` | memberships, classes, programs, years, periods, offerings, enrollments, groups, questions, modules, exams, attempts | tulisan bersamaan gagal alih-alih saling menimpa |
| **State machine via CHECK constraint** | status/State semua tabel | DB menolak transisi ilegal walau ada bug di aplikasi |
| **Soft delete + restore** | users via `is_active`, siswa/guru/admin via delete/restore endpoint | riwayat ujian tidak pernah hilang |
| **Append-only** | `academic_audit`, `module_versions` | jejak audit dan snapshot paket ujian tidak bisa diubah/dihapus |

## 4. State machine utama

- `academic_periods.status`: `open → closed` (menutup periode ditolak bila masih ada
  ujian `published` di periode itu yang jendelanya belum berakhir; lihat 8.5).
- `student_enrollments.state`: `active → {continued, promoted, repeated, graduated, withdrawn}`;
  hanya satu enrollment `active` per siswa per sekolah (partial unique index
  `uq_enrollment_active`); `ended_on` wajib terisi saat keluar dari `active`.
- `questions.status`: `draft → submitted → approved | rejected`; ditolak dapat diedit
  kembali ke `draft`.
- `class_exams.state`: `draft → published`; setelah publish paket soal beku di
  `module_versions`, dan peserta/roster dibekukan di `exam_participants`.
- `exam_attempts.status`: `in_progress → submitted → graded`
  (`submitted_reason`: `manual` atau `timeout`); `score` wajib ada sejak `submitted`,
  `pending_essays = 0` adalah syarat status `graded`.
- `jobs.status`: `pending → completed` (dengan `idempotency_key` unik per pemilik).
- `outbox`: baris dibuat dalam transaksi yang sama dengan perubahan data, lalu diantar
  ke WebSocket hub; `delivered_at` menandai selesai.

## 5. Ketergantungan pembuatan data (urutan nyata)

```text
users ─┬─< memberships >─ schools
       │                     │
       │                     ├─< subjects, expertise_programs, school_classes
       │                     ├─< academic_years ─< academic_periods
       │                     ├─< member/teacher/student_profiles
       │                     └─< outbox, academic_audit
       │
       └─< auth_sessions ─< refresh_tokens, external_identities

school_classes ─< class_offerings >── academic_periods
academic_periods ─< teaching_assignments >── school_classes + subjects + memberships(teacher)
academic_periods ─< coordination_groups >── subjects + memberships(coordinator)
coordination_groups ─< questions ; ─< exam_modules ─< module_versions
teaching_assignments ─< class_exams >── module_versions
class_exams ─< exam_participants >── student_enrollments
exam_participants ── exam_attempts
```

Tabel infrastruktur (`jobs`, `outbox`, `academic_audit`, `auth_sessions`,
`refresh_tokens`, `external_identities`) berdiri di samping alur domain.

## 6. Indeks penting (di luar PK/unique)

- `ix_memberships_user_id` — cari semua sekolah milik user saat login.
- `uq_enrollment_active` (partial, `WHERE state='active'`) — jaminan satu kelas aktif.
- `ix_enrollment_roster` — daftar siswa per kelas per periode.
- `ix_teaching_scope/teacher/class/subject` — agenda guru, kuota beban mengajar.
- `ix_questions_group_status` — antrean review bank soal per MGMP.
- `ix_module_versions_group`, `ix_class_exams_assignment` — riwayat paket & ujian.
- `ix_attempts_expiry` (partial, `WHERE status='in_progress'`) — reconciler timeout
  Celery hanya memindai attempt yang benar-benar berjalan.
- `ix_jobs_pending_school`, `ix_outbox_pending` (partial) — polling worker efisien.
- `ix_academic_audit_school_created` — halaman audit terurut waktu per sekolah.

## 7. Tabel saat ini vs kebutuhan masa depan

Skema sekarang **27 tabel** dan baru mencakup fondasi: identitas, katalog akademik,
orang, bank soal kolaboratif, paket ujian, dan pelaksanaan ujian. Belum ada tabel untuk
(modul berikutnya, lihat `PRD.md`): jadwal/roster mingguan, nilai rapor & KKM, kehadiran,
LMS/konten, tagihan/keuangan, analytics, notifikasi pengguna. Penambahan tabel baru
wajib mengikuti pola di bagian 3 (composite FK, revision, CHECK state machine, audit).

## 8. Koreksi dan pelengkap hasil verifikasi (2026-11-24)

Bagian ini diverifikasi dengan dua cara: (a) metadata model SQLAlchemy, dan (b) katalog
PostgreSQL setelah `alembic upgrade head` pada database kosong. `alembic check`
melaporkan tidak ada selisih antara model dan migrasi (head `b60a9c12de73`).
Bila ada pernyataan di bagian 1–7 yang berbeda dari bagian ini, **bagian ini yang benar**.

### 8.1 Cakupan Row Level Security (bukan semua tabel)

Dari 27 tabel, **20 tabel** memakai `ENABLE` + `FORCE ROW LEVEL SECURITY` dengan satu
policy `school_isolation` (berlaku untuk semua perintah, `USING` dan `WITH CHECK`):

```sql
school_id = NULLIF(current_setting('app.school_id', true), '')::uuid
```

Tanpa konteks sekolah hasilnya `NULL`, sehingga policy menolak (fail-closed).

| Kelompok | Tabel |
|---|---|
| RLS `FORCE` (20) | `academic_audit`, `academic_periods`, `academic_years`, `class_exams`, `class_offerings`, `coordination_groups`, `exam_attempts`, `exam_modules`, `exam_participants`, `expertise_programs`, `jobs`, `member_profiles`, `module_versions`, `questions`, `school_classes`, `student_enrollments`, `student_profiles`, `subjects`, `teacher_profiles`, `teaching_assignments` |
| Tanpa RLS (7) | `schools`, `users`, `memberships`, `auth_sessions`, `refresh_tokens`, `external_identities`, `outbox` |

Tujuh tabel tanpa RLS adalah identitas global dan dispatcher; aksesnya dibatasi di
use case (lihat `docs/README.md`), bukan oleh policy.

### 8.2 Trigger immutability (6 trigger, 5 fungsi)

Semua `BEFORE UPDATE OR DELETE ... FOR EACH ROW`, menolak dengan `ERRCODE 23514`.

| Tabel | Trigger → fungsi | Yang ditolak |
|---|---|---|
| `academic_audit` | `immutable_record` → `reject_academic_record_mutation()` | semua UPDATE dan DELETE |
| `module_versions` | `immutable_record` → `reject_academic_record_mutation()` | semua UPDATE dan DELETE |
| `exam_participants` | `preserve_roster` → `protect_exam_roster()` | semua UPDATE dan DELETE |
| `student_enrollments` | `preserve_enrollment` → `protect_enrollment_history()` | DELETE; UPDATE bila baris sudah bukan `active`; perubahan `id`, `school_id`, `student_id`, `period_id`, `class_id`, `created_at` |
| `class_exams` | `preserve_exam` → `protect_published_class_exam()` | DELETE ujian `published`; perubahan `id`, `school_id`, `period_id`, `class_id`, `assignment_id`, `module_version_id`; setelah publish perubahan `state`, `starts_at`, `ends_at`, `duration_minutes`; perubahan `results_released_at` setelah terisi |
| `exam_attempts` | `preserve_attempt` → `protect_exam_attempt()` | DELETE; perubahan `id`, `school_id`, `participant_id`, `started_at`, `deadline_at`, `total_points`; setelah keluar dari `in_progress`: kembali ke `in_progress` atau perubahan `answers`, `submitted_at`, `submitted_reason` |

Catatan: CHECK constraint hanya membatasi **nilai** status. Urutan transisi dijaga oleh
trigger di atas dan oleh service, bukan oleh CHECK.

### 8.3 Aturan ON DELETE

59 foreign key: **9 `CASCADE`**, 50 tanpa aksi (penghapusan induk ditolak).

`CASCADE` hanya pada: `auth_sessions.user_id`, `refresh_tokens.session_id`,
`external_identities.user_id`, `memberships.school_id`, `memberships.user_id`,
`outbox.school_id`, `subjects.school_id`,
`expertise_programs (school_id, school_level)`, `school_classes (school_id, school_level)`.

Semua tabel akademik, profil, soal dan ujian tidak memakai cascade, sehingga riwayat
tidak dapat terhapus lewat penghapusan induknya.

### 8.4 Isi kolom JSONB

| Kolom | Bentuk | Batas |
|---|---|---|
| `questions.content` | `{kind, prompt, options[{key, text}], correct_option, rubric}` | `kind`: `multiple_choice` / `essay`; `prompt` ≤ 12000; 2–8 opsi dengan `key` A–H unik (PG); esai wajib `rubric` ≤ 8000 dan tanpa opsi |
| `exam_modules.items` | `[{question_id, question_revision, points}]` | maksimal 200 butir (CHECK); `points` 1–1000 |
| `module_versions.snapshot` | `{title, total_points, items[{question_id, question_revision, points, author_id, content}]}` | `checksum` = SHA-256 dari JSON kanonik snapshot |
| `exam_attempts.answers` | `{<question_id>: <teks jawaban>}` | jawaban ≤ 8000 karakter; autosave maksimal 20 jawaban per permintaan |
| `exam_attempts.grading` | `{<question_id>: {points, source}}` | penilaian otomatis menulis `source` `automatic` (PG, esai kosong) atau `pending` (esai menunggu guru) |
| `outbox.payload` | bergantung `kind` | `kind` yang dipakai kode: `job.requested`, `user.event`, `subjects.changed` |
| `jobs.result`, `academic_audit.details` | objek bebas | `details` tidak menyimpan isi formulir |

### 8.5 Koreksi state machine (menggantikan bagian 4 bila berbeda)

- **Tutup periode** (`academic_periods.status` `open → closed`): ditolak (409) bila
  masih ada `class_exams` berstatus `published` di periode itu dengan `ends_at` di masa
  depan. Yang diperiksa adalah jendela ujian, **bukan** enrollment aktif.
- **Soal**: `draft`/`rejected` → `submitted` → `approved` | `rejected`. Soal `submitted`
  terkunci sampai direview. Mengedit soal mengembalikan status ke `draft` dan
  mengosongkan `review_note`. Setiap langkah menaikkan `revision`.
- **Publish paket**: `exam_modules.published_count + 1`, lalu baris baru
  `module_versions.version = published_count`.
- **Attempt**: saat submit/timeout, status menjadi `submitted` bila masih ada esai
  menunggu, selain itu langsung `graded`; `submitted_at = min(sekarang, deadline_at)`.
  Setelah guru menilai esai dan `pending_essays = 0`, status menjadi `graded`.
- **Transisi siswa**: enrollment asal diberi `state = <aksi>` dan `ended_on`; aksi
  `graduated` juga mengisi `student_profiles.status = graduated` + `graduated_on`, aksi
  `withdrawn` mengisi `student_profiles.status = withdrawn`.
- **Nonaktif/pulihkan anggota** bekerja pada `memberships.is_active` (per sekolah),
  bukan pada `users.is_active` (akun global).

## 9. Pemetaan struktur data SSH 2.0 → SSHF

SSH 2.0 memakai 40 koleksi MongoDB. Tabel berikut memetakan koleksi yang **sudah**
punya padanan relasional di SSHF, beserta field lama yang belum dibawa.

| Koleksi SSH 2.0 | Padanan SSHF | Field SSH 2.0 yang belum ada di SSHF |
|---|---|---|
| `users` (`login_id`, `email`, `roles[]`, `class_id`, `department_id`) | `users` + `memberships` + `external_identities` | `login_id`, `onboarding_completed`, `password_last_changed_at`; role kini satu per sekolah di `memberships` |
| `profiles` (biodata, `class_id`, `start_year`, `end_year`, foto) | `member_profiles` + `student_profiles` / `teacher_profiles` | `profile_picture_url`/`key`; kelas kini lewat `student_enrollments` |
| `classes` (`grade_level`, `expertise_id`, `name`, `academic_year`, `homeroom_teacher_id`) | `school_classes` + `class_offerings` | tidak ada; wali kelas kini per semester |
| `subjects` (`name`, `code`, `description`) | `subjects` | tidak ada |
| `expertise_programs` (`name`, `abbreviation`, `description`, `head_of_department_id`) | `expertise_programs` (`code`, `name`, `description`) | `head_of_department_id` |
| `academic_periods` (`year`, `semester`, `status`, tanggal) | `academic_years` + `academic_periods` | tidak ada |
| `teaching_assignments` | `teaching_assignments` | tidak ada |
| `coordination_assignments` (`subject_id`, `grade_level`, `coordinator_id`) | `coordination_groups` (ditambah `period_id`) | tidak ada |
| `question_banks` (`question_type`, `difficulty`, `question_text`, `options`, `points`, `tags`, `status`) | `questions` (`content` JSONB) | `difficulty`, `tags`; `points` kini di butir paket |
| `question_submissions` | `questions.status` + `review_note` | `purpose` |
| `question_sets` | `exam_modules` + `module_versions` | `is_public`, `access_permissions` |
| `exams` (`exam_type`, jendela waktu, `settings`, `proctor_ids`) | `class_exams` | `exam_type`, `shuffle_questions`, `shuffle_options`, `proctor_ids` |
| `exam_sessions` (`answers`, `question_map`, `interaction_logs`, `score`) | `exam_participants` + `exam_attempts` | `question_map`, `interaction_logs` |
| `activity_logs` (`ip_address`, `device_info`) | `academic_audit` | `ip_address`, `device_info` |

Koleksi SSH 2.0 yang **belum punya tabel** di SSHF (semua tetap in-scope menurut
`PRD.md` bagian 7):

- **LMS/konten (Prioritas #1):** `lessons`, `lesson_content`, `modules`,
  `course_modules`, `courses`, `course_families`, `course_versions`, `teacher_forks`,
  `course_pull_requests`, `course_change_history`, `course_class_settings`,
  `lesson_assignments`, `lesson_enrollments`, `course_enrollments`, `media_files`.
- **Progres siswa:** `student_progress`, `module_progress`, `course_progress`.
- **Analytics:** `exam_analytics`, `teacher_analytics`, `analytics_tasks`.
- **Lain-lain:** `notifications`, `system_state`, `teacher_transitions`,
  `teacher_assignment_logs`, `lesson_migration_logs`, berkas ekspor admin.

Tabel untuk koleksi di atas **belum dirancang**. Sesuai `PRD.md` bagian 8, rancangannya
dibuat saat modul diturunkan menjadi FR, dan wajib mengikuti aturan bagian 3 serta
8.1–8.3: `school_id` + composite FK, RLS `FORCE` dengan policy `school_isolation`,
`revision` untuk data yang diedit, CHECK untuk nilai status, tanpa cascade pada
riwayat, audit tanpa isi formulir, dan migrasi Alembic yang bisa di-downgrade.
