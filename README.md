# FastAPI Base

Bộ khung API dùng lại cho các dự án FastAPI: cấu trúc phân lớp, model có cột audit và soft delete, repository/service dùng chung, xác thực bằng token kiểu Laravel Sanctum, xử lý lỗi, log theo ngày, lưu file (local/S3), migration và seeder.

Kèm hai module mẫu: `users` (cũng là tài khoản đăng nhập) và `students` (CRUD thuần).

Dành cho người đã quen Laravel: mỗi phần có bảng đối chiếu với khái niệm tương ứng bên Laravel.

## Mục lục

1. [Công nghệ](#1-công-nghệ)
2. [Cài đặt và chạy](#2-cài-đặt-và-chạy)
3. [Cấu trúc thư mục](#3-cấu-trúc-thư-mục)
4. [Luồng một request](#4-luồng-một-request)
5. [Model, cột audit, soft delete](#5-model-cột-audit-soft-delete)
6. [Repository](#6-repository)
7. [Service và transaction](#7-service-và-transaction)
8. [Schema (request / response)](#8-schema-request--response)
9. [Xác thực (token kiểu Sanctum)](#9-xác-thực-token-kiểu-sanctum)
10. [Xử lý lỗi](#10-xử-lý-lỗi)
11. [Log](#11-log)
12. [Lưu file](#12-lưu-file)
13. [Migration và seeder](#13-migration-và-seeder)
14. [Cấu hình (.env)](#14-cấu-hình-env)
15. [Test](#15-test)
16. [Thêm một module CRUD mới](#16-thêm-một-module-crud-mới)
17. [Giới hạn đã biết](#17-giới-hạn-đã-biết)

---

## 1. Công nghệ

| Thành phần | Thư viện | Tương đương Laravel |
|---|---|---|
| Web framework | FastAPI 0.169 | Laravel routing + controller |
| ORM | SQLAlchemy 2.1 | Eloquent |
| Validate dữ liệu | Pydantic v2 | FormRequest + API Resource |
| Cấu hình | pydantic-settings | `config/*.php` + `.env` |
| Migration | Alembic | `php artisan migrate` |
| Database | MySQL 8.0.13+ (PyMySQL) | |
| Lưu file | tự viết, boto3 cho S3 | `Storage` facade |
| Test | pytest, moto (giả lập S3) | PHPUnit |

## 2. Cài đặt và chạy

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows; Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env              # rồi sửa DATABASE_URL
```

Tạo database (một lần), tạo bảng, seed dữ liệu:

```sql
CREATE DATABASE my_api CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

```bash
alembic upgrade head              # php artisan migrate
python -m app.seeders             # php artisan db:seed
```

Seeder in ra mật khẩu admin nếu `SEED_ADMIN_PASSWORD` để trống:

```
Admin created: admin@example.com / dJZOrUeDaJlQt1gc
```

Chạy server:

```bash
fastapi dev app/main.py           # dev, tự reload
fastapi run app/main.py           # production
```

- API docs (Swagger): http://127.0.0.1:8000/docs
- Health check: `GET /health`

Chạy test:

```bash
pytest
```

## 3. Cấu trúc thư mục

```
app/
├── main.py                 # tạo app, đăng ký router, middleware, exception handler
├── database.py             # engine, session, get_db(), transaction()
├── core/                   # hạ tầng dùng chung, không chứa nghiệp vụ
│   ├── config.py           # Settings đọc từ .env
│   ├── security.py         # hash mật khẩu, hash token, ContextVar current_user_id
│   ├── exceptions.py       # AppError, 401/403/404/422 và handler
│   ├── logging.py          # ghi log theo thư mục ngày
│   └── storage.py          # LocalStorage / S3Storage, save_upload()
├── models/                 # bảng DB (SQLAlchemy)            ~ app/Models
├── repositories/           # truy vấn DB                       ~ Repository pattern
├── services/               # nghiệp vụ, transaction            ~ app/Services
├── schemas/                # dữ liệu vào/ra (Pydantic)         ~ FormRequest + Resource
├── api/
│   ├── deps.py             # dependency xác thực (get_auth_user, CurrentUser)
│   └── routes/             # endpoint                          ~ routes/api.php + Controller
└── seeders/                # dữ liệu mẫu                       ~ database/seeders
migrations/                 # Alembic                           ~ database/migrations
tests/
storage/                    # log và file upload (bị gitignore) ~ storage/
```

Quy tắc phụ thuộc: `routes → services → repositories → models`. Lớp dưới không import lớp trên.

## 4. Luồng một request

Ví dụ `PATCH /api/v1/students/5` với body `{"age": 21}`:

```
1. get_auth_user (async)        đọc Bearer token → tra personal_access_tokens → load user
                                → gán current_user_id (ContextVar)
2. Pydantic                     validate body theo StudentUpdate → sai thì 422
3. route update_student         gọi service.update(5, data)
4. StudentService.update        mở transaction() → get_or_404 → _before_update → repo.update
5. BaseRepository.update        chặn cột hệ thống → setattr → flush
6. BaseModel (onupdate)         updated_at = now(), updated_by = current_user_id
7. transaction()                commit
8. route                        trả object → FastAPI chuyển qua StudentOut → JSON
```

Lỗi ở bất kỳ bước nào (`NotFoundError`, `FieldError`...) đi tới exception handler và được trả về dạng `{"detail": ...}`.

## 5. Model, cột audit, soft delete

File: [app/models/base.py](app/models/base.py)

```python
class Student(SoftDeleteMixin, BaseModel):
    __tablename__ = "students"

    name: Mapped[str] = mapped_column(String(255))
    age: Mapped[int]
```

**`BaseModel`** (abstract, không tạo bảng) cho mọi model các cột:

| Cột | Giá trị |
|---|---|
| `id` | khoá chính, luôn đứng đầu bảng |
| `created_at` | giờ DB (`now()`) lúc INSERT |
| `created_by` | id user đang đăng nhập |
| `updated_at` | giờ DB lúc INSERT và mỗi lần UPDATE |
| `updated_by` | id user đang đăng nhập, mỗi lần UPDATE |

`created_by` / `updated_by` lấy từ `current_user_id` (ContextVar) do dependency xác thực gán. Request không đăng nhập (hoặc seeder) thì là `NULL`.

**`SoftDeleteMixin`** thêm `del_flag` (0/1), `deleted_at`, `deleted_by`:

- `repo.delete(obj)` đặt `del_flag = 1` thay vì DELETE.
- Mọi câu SELECT tự thêm `WHERE del_flag = 0`, kể cả join và relationship. Không cần nhớ viết điều kiện này.
- Muốn đọc cả bản ghi đã xoá (như `withTrashed()`):

```python
stmt = select(User).where(User.email == email).execution_options(include_deleted=True)
repo.get(5, include_deleted=True)
```

| Laravel | Ở đây |
|---|---|
| `use SoftDeletes` | kế thừa `SoftDeleteMixin` |
| `withTrashed()` | `.execution_options(include_deleted=True)` |
| `$model->delete()` | `repo.delete(obj)` |
| `forceDelete()` | `repo.force_delete(obj)` |
| `restore()` | `repo.restore(id)` |
| `$timestamps`, created_by observer | có sẵn trong `BaseModel` |

Model không kế thừa `SoftDeleteMixin` thì `delete()` là xoá thật.

## 6. Repository

File: [app/repositories/base.py](app/repositories/base.py). Repository chỉ truy vấn và `flush()`, **không bao giờ commit**.

```python
class StudentRepository(BaseRepository[Student]):
    model = Student
    sortable = ("id", "name", "age", "created_at")   # cột client được phép sort

    def _filter(self, stmt, params):                 # biến query string thành WHERE
        if params.get("name"):
            stmt = stmt.where(Student.name.contains(params["name"]))
        if params.get("min_age") is not None:
            stmt = stmt.where(Student.age >= params["min_age"])
        return stmt
```

| Method | Tác dụng |
|---|---|
| `get(id, include_deleted=False)` | một bản ghi hoặc `None` |
| `get_or_404(id)` | như trên, không có thì `NotFoundError` (404) |
| `get_many(ids)` | nhiều bản ghi theo danh sách id |
| `find_by(**filters)` / `first_by(**filters)` | `where(...)->get()` / `->first()` |
| `count(**filters)` | đếm |
| `create(data)` / `update(obj, data)` | ghi, rồi `flush` |
| `delete(obj)` / `force_delete(obj)` / `restore(id)` | xem phần 5 |
| `paginate(page, size, sort, direction, params)` | trả `Page(items, total, page, size)` |

Ghi chú:

- `create` / `update` từ chối các cột hệ thống (`id`, `created_*`, `updated_*`, `del_flag`, `deleted_*`) bằng `ValueError`. Key không phải cột thì bị bỏ qua. Dữ liệu từ client luôn phải qua schema Pydantic trước, đó mới là whitelist thật (vai trò của `$fillable`).
- `paginate`: cột sort không nằm trong `sortable` thì quay về `id`. Luôn thêm `id` làm tie-break để phân trang không lặp hay sót dòng. `total` đã loại bản ghi soft delete.

## 7. Service và transaction

File: [app/services/base.py](app/services/base.py)

```python
class StudentService(BaseService[Student]):
    repository_class = StudentRepository
```

Có sẵn `paginate`, `get`, `create(schema)`, `update(id, schema)`, `delete(id)`. Nghiệp vụ riêng viết vào hook:

```python
class UserService(BaseService[User]):
    repository_class = UserRepository

    def _before_create(self, values):
        self._check_email_free(values["email"])              # lỗi → FieldError (422)
        values["password_hash"] = hash_password(values.pop("password"))
        return values

    def _before_update(self, obj, values):
        ...
        return values
```

`update` chỉ ghi những field client gửi lên (`exclude_unset`): field không gửi thì giữ nguyên giá trị.

### Transaction

File: [app/database.py](app/database.py). `transaction(db)` tương đương `DB::transaction()`:

- Chạy hết không lỗi thì commit. Có exception thì rollback toàn bộ.
- Lồng nhau thì lớp trong dùng savepoint, **chỉ lớp ngoài cùng commit**.

Mỗi method ghi của service đã tự bọc `transaction()`. Gọi lẻ thì service tự commit. Muốn gộp nhiều service vào một transaction thì bọc bên ngoài:

```python
from app.database import transaction

with transaction(db):
    user = UserService(db).create(user_data)        # savepoint
    StudentService(db).create(student_data)         # savepoint
# commit một lần ở đây; lỗi ở bất kỳ dòng nào → rollback cả hai
```

Lớp trong lỗi mà bị `try/except` bắt thì chỉ rollback về savepoint của nó, lớp ngoài vẫn chạy tiếp (giống Laravel).

## 8. Schema (request / response)

File: [app/schemas/](app/schemas/)

```python
class StudentCreate(BaseSchema):          # body POST, tương đương FormRequest
    name: str = Field(max_length=255)
    age: int = Field(ge=0, le=150)
    email: EmailStr

class StudentOut(BaseSchema):             # response, tương đương API Resource
    id: int
    name: str
    created_at: datetime
```

- `BaseSchema` bật `from_attributes`: route trả thẳng object SQLAlchemy, FastAPI tự chuyển qua schema output. Field không khai báo trong `XxxOut` (vd `password_hash`) không bao giờ lộ ra.
- Schema update khai báo `name: str = Field(default=None)` (không có `| None`): không gửi thì giữ nguyên, gửi `null` thì 422 (vì cột NOT NULL).
- `PageParams` dùng chung cho mọi endpoint danh sách: `?page=1&size=20&sort=name&direction=asc` (`size` tối đa 100).
- `PageOut[XxxOut]` cho response danh sách: `{"items": [...], "total", "page", "size"}`.

## 9. Xác thực (token kiểu Sanctum)

Cơ chế giống Laravel Sanctum (API token): token ngẫu nhiên (opaque), DB chỉ lưu hash, mỗi request tra DB. Không dùng JWT và refresh token, vì đã tra DB mỗi request thì token sống lâu vẫn thu hồi được ngay.

| Endpoint | Auth | Mô tả |
|---|---|---|
| `POST /api/v1/auth/register` | không | đăng ký |
| `POST /api/v1/auth/login` | không | `{email, password, device_name?}` → `{access_token, token_type: "bearer"}` |
| `POST /api/v1/auth/logout` | có | thu hồi token của thiết bị hiện tại |
| `GET /api/v1/auth/me` | có | user đang đăng nhập |
| `/api/v1/users/*`, `/api/v1/students/*` | có | CRUD mẫu |

Gọi API:

```
Authorization: Bearer 12|kq3Jx...
```

Hoạt động:

- Token có dạng `{id}|{chuỗi ngẫu nhiên 256 bit}` và chỉ hiện một lần lúc login. Bảng `personal_access_tokens` lưu `sha256` của chuỗi.
- Mỗi request kiểm tra:
  - token tồn tại và hash khớp
  - token chưa hết hạn (`expires_at`)
  - user còn tồn tại và `is_active`

  Đồng thời cập nhật `last_used_at`.
- Logout chỉ xoá token của thiết bị hiện tại. Các thiết bị khác vẫn đăng nhập.
- Đổi mật khẩu thì xoá mọi token của user (mọi thiết bị phải đăng nhập lại).
- Xoá hoặc khoá user thì token của user đó bị từ chối ngay ở request kế tiếp.
- Login sai luôn trả cùng một câu `Invalid email or password`, và thời gian phản hồi như nhau dù email có tồn tại hay không.

Bảo vệ route:

```python
# main.py: cả router
app.include_router(students.router, prefix="/api/v1", dependencies=[Depends(get_auth_user)])

# hoặc trong route, khi cần chính user
from app.api.deps import CurrentUser

@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return user
```

| Laravel Sanctum | Ở đây |
|---|---|
| `$user->createToken($device)->plainTextToken` | `TokenService(db).create(user, device)` |
| `auth:sanctum` middleware | `Depends(get_auth_user)` |
| `$request->user()` | `user: CurrentUser` |
| `currentAccessToken()->delete()` | `POST /auth/logout` |
| `$user->tokens()->delete()` | tự động khi đổi mật khẩu |
| `config('sanctum.expiration')` | `TOKEN_EXPIRE_MINUTES` |

> **Vì sao `get_auth_user` là `async`?** FastAPI chạy dependency `def` (sync) trong worker thread, trên một *bản sao* context. Giá trị gán vào ContextVar ở đó sẽ mất khi hàm trả về, nên `created_by` sẽ luôn `NULL`. Dependency `async` chạy trong context gốc của request, nên giá trị còn nguyên cho route, service và model. Phần tra DB (blocking) được đẩy sang thread bằng `run_in_threadpool` để không chặn event loop.

## 10. Xử lý lỗi

File: [app/core/exceptions.py](app/core/exceptions.py). Raise ở bất kỳ đâu (service, repository, dependency), handler sẽ trả JSON.

| Exception | HTTP | Dùng khi |
|---|---|---|
| `AppError("...")` | 400 | vi phạm nghiệp vụ, vd huỷ đơn đã giao |
| `UnauthorizedError` | 401 | chưa đăng nhập, token sai hoặc hết hạn (kèm `WWW-Authenticate: Bearer`) |
| `ForbiddenError` | 403 | đã đăng nhập nhưng không có quyền |
| `NotFoundError` | 404 | không tìm thấy (`get_or_404` tự raise) |
| `FieldError(field, msg, type=...)` | 422 | lỗi field cần tra DB (trùng email...) |
| Pydantic (tự động) | 422 | sai kiểu, thiếu field, sai độ dài... |
| Exception khác | 500 | ghi log đầy đủ traceback, trả `{"detail": "Internal server error"}` |

Mọi lỗi cùng dạng `{"detail": ...}`. `FieldError` trả 422 **đúng format của Pydantic**, nên frontend hiển thị lỗi dưới field theo cùng một cách:

```json
{"detail": [{"type": "unique", "loc": ["body", "email"], "msg": "Email already registered", "input": "an@x.com"}]}
```

Lưu ý: `FieldError` chạy trong service, tức là *sau* khi Pydantic validate xong. Nếu body vừa sai format vừa trùng email thì client nhận lỗi format trước.

## 11. Log

File: [app/core/logging.py](app/core/logging.py). Tách file theo ngày và theo mức, giống channel `daily` của Laravel:

```
storage/logs/2026-12-30/
├── info.log
├── warning.log
├── error.log              # gồm cả CRITICAL
├── payment-info.log       # khi log có extra={"log_file": "payment"}
└── payment-error.log
```

```python
import logging
logger = logging.getLogger(__name__)          # tên phải bắt đầu bằng "app."

logger.info("Order %s created", order.id)
logger.warning("Retry payment", extra={"log_file": "payment"})
logger.exception("Gateway failed")             # kèm traceback
```

- Lỗi 500 tự ghi vào `error.log`: method, path (không có query string), ip, user id, user-agent và **toàn bộ traceback**, kể cả frame của thư viện.
- Dữ liệu do client gửi được bỏ ký tự xuống dòng trước khi ghi, để không giả được dòng log.
- Không bật `debug=True` cho `FastAPI()`: ở chế độ debug, Starlette trả trang traceback và bỏ qua handler, nên lỗi không vào log.

## 12. Lưu file

File: [app/core/storage.py](app/core/storage.py). Chọn driver bằng `STORAGE_DRIVER=local|s3` (S3 dùng được với MinIO, Cloudflare R2, DigitalOcean Spaces qua `S3_ENDPOINT_URL`).

```python
from fastapi import UploadFile
from app.core.storage import get_storage, save_upload

@router.post("/students/{student_id}/avatar")
async def upload_avatar(student_id: int, file: UploadFile):
    key = await save_upload(file, folder="avatars", allowed_ext={".jpg", ".png"}, max_bytes=2_000_000)
    # lưu `key` vào DB, vd: avatars/2026/12/3f2a...e1.png
    return {"key": key, "url": get_storage().url(key)}
```

`save_upload`:

- kiểm tra đuôi file theo whitelist (không tin header `Content-Type`)
- kiểm tra dung lượng và file rỗng; lỗi trả 422 trên field `file`
- đặt tên mới bằng uuid
- ghi file trong thread

`Storage` có `save`, `read`, `delete`, `exists`, `url(key, expires)`:

- Local: `url()` trả `/files/<key>`, phục vụ bằng StaticFiles.
- S3: `url()` trả presigned URL, hoặc `S3_PUBLIC_URL/<key>` nếu đặt URL công khai.

Key được kiểm tra chống path traversal (`..`, đường dẫn tuyệt đối...).

## 13. Migration và seeder

### Migration (Alembic)

| Laravel | Alembic |
|---|---|
| `make:migration` | `alembic revision --autogenerate -m "add phone to students"` |
| `migrate` | `alembic upgrade head` |
| `migrate:rollback` | `alembic downgrade -1` |
| `migrate:reset` | `alembic downgrade base` |
| `migrate:status` | `alembic current`, `alembic history` |

- `migrations/env.py` đọc `DATABASE_URL` từ `.env` (cùng nguồn với app).
- Tên file migration bắt đầu bằng ngày giờ, như Laravel.
- `--autogenerate` so sánh model với DB đang kết nối và sinh bản nháp. **Luôn đọc file sinh ra trước khi chạy**: Alembic không nhận ra đổi tên cột, nó sẽ sinh lệnh xoá cột cũ và thêm cột mới, làm mất dữ liệu.
- Model mới phải được import trong [app/models/\_\_init\_\_.py](app/models/__init__.py), nếu không autogenerate sẽ không thấy.
- `tests/test_migrations.py` fail khi model đổi mà chưa có migration.

### Seeder

```bash
python -m app.seeders              # chạy tất cả, theo thứ tự trong SEEDERS
python -m app.seeders users        # chỉ một seeder (như --class)
```

- [app/seeders/\_\_init\_\_.py](app/seeders/__init__.py): `SEEDERS` là danh sách theo thứ tự chạy (vai trò của `DatabaseSeeder`). Tất cả chạy trong một transaction: một seeder lỗi thì không ghi gì.
- `users`: tạo admin (`SEED_ADMIN_EMAIL`). Chạy lại được, email đã có thì bỏ qua. Không có mật khẩu mặc định: để trống `SEED_ADMIN_PASSWORD` thì sinh ngẫu nhiên và in ra một lần.
- `students`: thêm 20 student mẫu mỗi lần chạy.

Thêm seeder: tạo `app/seeders/<tên>.py` có hàm `run(db)`, rồi thêm vào `SEEDERS`. Nên tạo dữ liệu qua service (để có hash mật khẩu, kiểm tra trùng...).

## 14. Cấu hình (.env)

Xem [.env.example](.env.example). Biến môi trường ghi đè `.env`.

| Biến | Mặc định | Ghi chú |
|---|---|---|
| `DATABASE_URL` | (bắt buộc) | `mysql+pymysql://user:pass@localhost:3306/my_api` |
| `APP_NAME` | `Demo API` | tiêu đề Swagger |
| `LOG_DIR` / `LOG_LEVEL` | `storage/logs` / `INFO` | |
| `CORS_ORIGINS` | `[]` | JSON list, vd `["http://localhost:3000"]`; rỗng = không cho origin nào |
| `TOKEN_EXPIRE_MINUTES` | trống | trống = token sống tới khi logout |
| `STORAGE_DRIVER` | `local` | `local` hoặc `s3` |
| `STORAGE_LOCAL_DIR` / `STORAGE_LOCAL_URL` | `storage/app` / `/files` | |
| `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_PUBLIC_URL` | | để trống key thì boto3 đọc `AWS_*` hoặc IAM role |
| `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` | `admin@example.com` / trống | |

Thêm cấu hình mới: khai báo field trong `Settings` ([app/core/config.py](app/core/config.py)) và thêm vào `.env.example`, rồi dùng `from app.core.config import settings`.

## 15. Test

```bash
pytest                      # toàn bộ
pytest tests/test_api.py    # một file
pytest -k login             # theo tên
```

| File | Phạm vi |
|---|---|
| `test_api.py` | gọi HTTP qua `TestClient` trên SQLite in-memory: CRUD, phân trang, auth, logout, đổi mật khẩu |
| `test_service.py` | service, transaction lồng nhau, quy tắc email |
| `test_repository.py` | soft delete, cột hệ thống, paginate |
| `test_exceptions.py`, `test_logging.py`, `test_storage.py` | hạ tầng (S3 giả lập bằng moto) |
| `test_migrations.py` | migration khớp model |
| `test_seeders.py` | seeder chạy lại được |

- `tests/conftest.py` chuyển log và file upload của test vào thư mục tạm, không ghi vào `storage/` thật.
- Test dùng SQLite cho nhanh. Engine test bật `autocommit=False` để savepoint hoạt động như trên MySQL.

## 16. Thêm một module CRUD mới

Ví dụ module `courses`:

1. **Model** `app/models/course.py`:

   ```python
   class Course(SoftDeleteMixin, BaseModel):
       __tablename__ = "courses"
       title: Mapped[str] = mapped_column(String(255))
   ```

   Thêm `from app.models.course import Course` vào `app/models/__init__.py`.

2. **Migration**: `alembic revision --autogenerate -m "create courses"`, đọc lại file, rồi `alembic upgrade head`.

3. **Repository** `app/repositories/course.py`: `model = Course`, `sortable`, và `_filter` nếu có bộ lọc.

4. **Schema** `app/schemas/course.py`: `CourseCreate`, `CourseUpdate` (field `default=None`, không có `| None`), `CourseOut`.

5. **Service** `app/services/course.py`: `repository_class = CourseRepository`, thêm hook nếu có nghiệp vụ.

6. **Route** `app/api/routes/courses.py`: copy từ `students.py` rồi đổi tên.

7. **Đăng ký** trong `app/main.py`:

   ```python
   app.include_router(courses.router, prefix="/api/v1", dependencies=protected)
   ```

8. **Test**: thêm case vào `tests/test_api.py`. Đường dẫn mới cũng phải thêm vào `test_health_and_openapi`.

## 17. Giới hạn đã biết

| Vấn đề | Hướng xử lý khi cần |
|---|---|
| Chưa có phân quyền: user đã đăng nhập sửa/xoá được user khác | thêm `role` + `ForbiddenError`, hoặc policy |
| Chưa giới hạn số lần login sai | rate limit theo ip + email |
| Email không có unique index (để đăng ký lại sau soft delete): hai request đăng ký đến cùng lúc có thể cùng lọt | unique index trên generated column `email if del_flag = 0 else NULL` |
| `last_used_at` ghi DB ở mọi request | chỉ ghi khi giá trị cũ đã quá N phút |
| Token hết hạn vẫn nằm trong bảng | lệnh dọn định kỳ (như `sanctum:prune-expired`) |
| File local công khai: ai có URL đều tải được | route tải file có kiểm tra quyền, hoặc S3 private + presigned URL |
| `save_upload` đọc cả file vào RAM (giới hạn bởi `max_bytes`) | stream lên storage khi file lớn |
| Response 500 không có header CORS (giới hạn của Starlette) | xem lỗi thật trong `error.log` |
| Cột thời gian dùng `DEFAULT (now())` | cần MySQL 8.0.13+ / MariaDB 10.2+ |
