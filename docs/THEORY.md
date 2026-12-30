# Lý thuyết dùng trong dự án

Ghi chú các khái niệm và cơ chế mà code trong dự án dựa vào. Mỗi mục trả lời ba câu hỏi: **là gì**, **dùng ở đâu**, **vì sao**.

Hướng dẫn sử dụng bộ base nằm ở [README.md](../README.md). File này giải thích *tại sao code được viết như vậy*.

## Mục lục

1. [Python](#1-python)
2. [ASGI, async và threadpool](#2-asgi-async-và-threadpool)
3. [FastAPI](#3-fastapi)
4. [Pydantic](#4-pydantic)
5. [SQLAlchemy](#5-sqlalchemy)
6. [Transaction và savepoint](#6-transaction-và-savepoint)
7. [Kiến trúc và design pattern](#7-kiến-trúc-và-design-pattern)
8. [Xác thực](#8-xác-thực)
9. [Bảo mật](#9-bảo-mật)
10. [Logging](#10-logging)
11. [Lưu file và S3](#11-lưu-file-và-s3)
12. [Migration (Alembic)](#12-migration-alembic)
13. [Kiểm thử](#13-kiểm-thử)
14. [Git](#14-git)

---

## 1. Python

### Package và `__init__.py`

- **Là gì:** thư mục có `__init__.py` là một *package*. Python chạy file này khi package được import lần đầu.
- **Dùng ở đâu:**
  - `app/models/__init__.py` import mọi model để đăng ký bảng lên `Base.metadata`. Alembic và `create_all` chỉ thấy những bảng đã được import.
  - `app/seeders/__init__.py` chứa luôn logic `seed()`, còn `__main__.py` là điểm vào khi chạy `python -m app.seeders`.
- **Vì sao:** model nào chưa được import thì SQLAlchemy không biết bảng đó tồn tại, và migration sẽ "quên" nó.

### `__main__.py` và `python -m`

`python -m app.seeders` chạy `app/seeders/__main__.py` với thư mục dự án nằm trong `sys.path`, nên `import app...` hoạt động. Chạy thẳng `python app/seeders/__main__.py` thì không import được.

### Type hint, Generic, TypeVar

```python
ModelT = TypeVar("ModelT", bound=BaseModel)

class BaseRepository(Generic[ModelT]):
    def get(self, id: int) -> ModelT | None: ...

class StudentRepository(BaseRepository[Student]): ...
```

- **Là gì:** `TypeVar` là biến kiểu, `Generic[...]` làm một class nhận tham số kiểu. Python không kiểm tra type hint lúc chạy; IDE và mypy mới dùng chúng.
- **Dùng ở đâu:** `BaseRepository`, `BaseService`, `Page`, `PageOut[T]`.
- **Vì sao:** IDE biết `StudentRepository().get()` trả `Student`, nên gợi ý đúng thuộc tính. Riêng FastAPI và Pydantic *có* đọc type hint lúc chạy, để validate và sinh tài liệu OpenAPI.

### `Annotated`

```python
Service = Annotated[StudentService, Depends(get_service)]
```

- **Là gì:** gắn thêm metadata vào một kiểu: phần kiểu dành cho IDE, phần metadata dành cho framework.
- **Vì sao:** định nghĩa dependency một lần rồi dùng lại ở mọi route (`service: Service`), không phải lặp `= Depends(...)` trong từng route.

### `ClassVar`, class attribute

`sortable: ClassVar[tuple[str, ...]] = ("id",)` và `repository_class = StudentRepository` là cấu hình chung của cả class, mỗi subclass ghi đè. Đây là cách khai báo tương tự `protected $fillable` trong Laravel.

### `dataclass`

`Page` là `@dataclass`: Python tự sinh `__init__` và `__repr__` cho một class chỉ dùng để chứa dữ liệu.

### `IntEnum`

`DelFlag.ON == 1` cho kết quả `True`. Code đọc rõ nghĩa hơn số 0/1 trần, mà khi ghi xuống DB vẫn là số nguyên.

### `ABC` và `abstractmethod`

`Storage(ABC)` định nghĩa một interface. Class con quên viết một method thì báo lỗi ngay lúc khởi tạo, không đợi tới khi gọi method đó.

### `@property`

`is_deleted` đọc như một thuộc tính (`obj.is_deleted`), nhưng thực chất được tính từ `del_flag`.

### Context manager và `@contextmanager`

```python
@contextmanager
def transaction(db):
    ...
    yield db
    db.commit()
```

- **Là gì:** đối tượng dùng được với `with`, có hai phần: code chạy khi vào khối và code chạy khi ra khối. Khi ra khối vì exception, phần thoát vẫn chạy. Code trước `yield` là phần vào, code sau `yield` là phần ra.
- **Dùng ở đâu:**
  - `transaction()`: commit hoặc rollback.
  - `get_db()` (dạng generator): đóng session.
  - `with path.open()`: đóng file.
- **Vì sao:** việc dọn dẹp (rollback, close) luôn xảy ra, kể cả khi có lỗi. Tương đương `try/finally` nhưng gọn hơn.

### Generator dependency (`yield`)

`get_db()` dùng `yield db` rồi `finally: db.close()`. FastAPI chạy phần trước `yield` lúc bắt đầu request, và phần sau `yield` khi response đã gửi xong.

### `ContextVar`

```python
current_user_id: ContextVar[int | None] = ContextVar("current_user_id", default=None)
```

- **Là gì:** biến toàn cục nhưng có giá trị riêng cho từng *context*. Mỗi request chạy trong một asyncio task, và mỗi task có context riêng.
- **Dùng ở đâu:** `get_auth_user` gán giá trị. `BaseModel` (`default=get_current_user_id`), `repo.delete` (`deleted_by`) và log lỗi 500 đọc giá trị.
- **Vì sao:** model không có cách nào nhận `request`, nhưng vẫn cần biết ai đang thao tác. Biến toàn cục thông thường sẽ bị request khác ghi đè khi các request chạy song song.
- **Bẫy:** xem [mục 2](#contextvar-qua-thread-vì-sao-dependency-xác-thực-phải-async).

### `functools.lru_cache`

`get_storage()` có `@lru_cache`: lần gọi đầu tạo client S3, các lần sau trả lại đúng client đó. Hàm trở thành singleton mà không cần viết class.

### Walrus, `partition`, `removeprefix`

- `raw.partition("|")` tách chuỗi một lần theo ký tự đầu tiên, trả về `(trước, dấu tách, sau)`. Không tìm thấy dấu tách thì phần giữa rỗng, nên kiểm tra định dạng token dễ.
- `str.isdigit()` trả `True` cho `"²"`, nhưng `int("²")` lại báo lỗi. Vì vậy id token được kiểm tra bằng regex `\d{1,18}` trên chữ số ASCII.

---

## 2. ASGI, async và threadpool

### Event loop

- **Là gì:** uvicorn chạy **một** event loop, xử lý xen kẽ nhiều request. Một hàm `async def` nhường quyền chạy cho request khác tại mỗi `await`.
- **Hệ quả:** code *blocking* (truy vấn DB đồng bộ, gọi S3 bằng boto3, `time.sleep`) đặt trong `async def` sẽ đứng chờ mà không nhường. Trong lúc đó **mọi request khác bị treo**.

### FastAPI chạy hàm `def` trong threadpool

- Route hoặc dependency viết bằng `def` (đồng bộ) được FastAPI đẩy sang worker thread (`anyio`), nên không chặn event loop.
- Dự án dùng `def` cho mọi route có truy vấn DB, vì SQLAlchemy ở đây chạy đồng bộ.
- Trong hàm `async def`, mọi lời gọi blocking phải bọc bằng `await run_in_threadpool(fn, ...)`:
  - `save_upload` gọi `storage.save` (S3)
  - `get_auth_user` gọi `TokenService.authenticate` (DB)

### ContextVar qua thread: vì sao dependency xác thực phải `async`

Kết quả thí nghiệm đã chạy:

| Dependency gán `uid` | Route đọc được |
|---|---|
| `def` (sync) | `None` |
| `async def` | giá trị đúng |

- Trước khi chạy một hàm sync trong thread, anyio **chụp một bản sao** context (`copy_context()`). Hàm sync gán ContextVar là gán vào bản sao. Hàm chạy xong thì bản sao bị bỏ, nên giá trị mất.
- Dependency `async` chạy ngay trong context gốc của request, nên giá trị còn lại cho mọi code chạy sau. Route sync chạy sau đó nhận một bản sao chụp *sau* khi đã gán, nên vẫn đọc được giá trị.
- Kết luận cho dự án: `get_auth_user` là `async` (để gán ContextVar), còn phần tra DB bên trong đẩy sang thread (để không chặn event loop).

---

## 3. FastAPI

### Dependency Injection (`Depends`)

- **Là gì:** khai báo trong tham số những thứ route cần. FastAPI tự tạo và truyền vào, và các dependency có thể phụ thuộc lẫn nhau.
- **Cache theo request:** trong một request, mỗi dependency chỉ chạy một lần. `get_auth_user` và `get_service` cùng phụ thuộc `get_db`, nên **dùng chung một Session**. Nhờ vậy user do auth load ra và dữ liệu service ghi nằm trong cùng một transaction.
- **`dependencies=[...]`** trên router hoặc trong `include_router`: chạy dependency mà route không cần nhận giá trị trả về. Dự án bảo vệ cả router bằng cách này (`protected = [Depends(get_auth_user)]`).
- **`dependency_overrides`:** test thay `get_db` bằng session SQLite. Không cần sửa code của app.

### Khai báo request và response bằng type hint

- `def create(data: StudentCreate)`: body JSON được validate theo schema, sai thì tự trả 422.
- `-> StudentOut`: kiểu trả về được dùng làm *response model*. FastAPI lọc response qua schema này, nên field không khai báo (`password_hash`) không bao giờ ra ngoài.
- `paging: Annotated[PageParams, Query()]`: cả một model Pydantic làm query string, dùng chung cho mọi endpoint danh sách.

### Exception handler

`@app.exception_handler(AppError)` bắt mọi lỗi nghiệp vụ và chuyển thành JSON. Code nghiệp vụ chỉ cần `raise`, không phải tự tạo response.

### `debug=True` làm mất log

Khi `debug=True`, Starlette tự trả trang traceback cho lỗi 500 **trước khi** handler `Exception` kịp chạy, nên lỗi không vào file log. Vì vậy dự án không bật debug cho `FastAPI()`.

### Middleware: CORS

- **Là gì:** trình duyệt chặn JavaScript gọi API khác origin (khác domain, port hoặc scheme), trừ khi server cho phép bằng các header `Access-Control-Allow-*`.
- **Preflight:** với request "không đơn giản" (vd có header `Authorization`), trình duyệt gửi `OPTIONS` hỏi trước. Server trả 200 kèm header cho phép thì trình duyệt mới gửi request thật.
- **`allow_credentials`:** chỉ cần khi dùng cookie. Token ở đây gửi qua header nên để tắt.
- **Giới hạn:** `ServerErrorMiddleware` của Starlette nằm ngoài CORS, nên response 500 không có header CORS. Trình duyệt sẽ báo "CORS error" thay vì lỗi 500.
- CORS chỉ là cơ chế của **trình duyệt**. Nó không bảo vệ API khỏi curl hay Postman.

### `HTTPBearer(auto_error=False)`

Đọc header `Authorization: Bearer <token>`. Đặt `auto_error=False` để khi thiếu header nhận về `None` rồi tự raise `UnauthorizedError`, giữ cùng dạng lỗi `{"detail"}` với mọi lỗi khác. Swagger cũng hiện nút "Authorize" nhờ khai báo này.

### `request.state`

Chỗ gắn dữ liệu riêng cho request hiện tại. Dependency auth ghi `request.state.token_id`, route logout đọc lại để biết token nào cần xoá.

### `StaticFiles`

`app.mount("/files", StaticFiles(...))` phục vụ file trong `storage/app` khi dùng driver `local`, tương tự `php artisan storage:link`.

---

## 4. Pydantic

| Khái niệm | Dùng ở đâu | Ý nghĩa |
|---|---|---|
| `BaseModel` (của Pydantic) | `BaseSchema` | class dữ liệu, tự validate khi khởi tạo. *Khác* với `BaseModel` của SQLAlchemy trong `app/models/base.py` |
| `ConfigDict(from_attributes=True)` | `BaseSchema` | đọc dữ liệu từ thuộc tính object (row SQLAlchemy), không chỉ từ dict |
| `Field(ge=, le=, max_length=, min_length=)` | các schema | ràng buộc giá trị |
| `EmailStr` | `UserCreate` | kiểm tra định dạng email (thư viện `email-validator`) |
| `Literal["asc", "desc"]` | `PageParams` | chỉ nhận đúng các giá trị liệt kê |
| `Generic[T]` | `PageOut[StudentOut]` | schema phân trang dùng cho mọi kiểu item |
| `model_dump()` | `BaseService.create` | schema thành dict |
| `model_dump(exclude_unset=True)` | `BaseService.update` | chỉ lấy field client **có gửi**, đây là nền của PATCH |

### Partial update và `null`

```python
name: str = Field(default=None, max_length=255)  # type: ignore[assignment]
```

- Có `default` nên field không bắt buộc: không gửi thì giữ giá trị cũ.
- Kiểu là `str`, không phải `str | None`: gửi `null` thì trả 422. Nếu kiểu là `str | None`, giá trị `null` sẽ đi tới cột NOT NULL và DB báo lỗi 500.

### pydantic-settings

`Settings(BaseSettings)` đọc biến môi trường và `.env`, rồi ép kiểu: `"false"` thành `bool`, chuỗi JSON thành `list[str]` (`CORS_ORIGINS`). Field không có default là bắt buộc: thiếu thì app báo lỗi ngay khi khởi động, không đợi lúc chạy mới lỗi.

### Thứ tự validate

Pydantic validate xong *toàn bộ body* rồi route mới chạy. Lỗi cần tra DB (trùng email) chỉ kiểm tra được trong service, tức là **sau** lỗi định dạng. `FieldError` trả 422 đúng format của Pydantic để frontend hiển thị theo cùng một cách.

---

## 5. SQLAlchemy

### Declarative mapping

```python
class Base(DeclarativeBase): ...

class BaseModel(Base):
    __abstract__ = True
    id: Mapped[int] = mapped_column(primary_key=True, sort_order=-1)
```

- `Mapped[int]`: kiểu Python của cột. `Mapped[int | None]` nghĩa là cột cho phép NULL.
- `__abstract__ = True`: class chỉ để kế thừa cột, không tạo bảng.
- **Mixin** (`SoftDeleteMixin`): class thường chứa cột, ghép vào model nào cần.
- `sort_order=-1`: cột `id` đứng đầu bảng, dù được khai báo ở class cha.

### `default`, `server_default`, `onupdate`

| | Chạy ở đâu | Dùng cho |
|---|---|---|
| `default=get_current_user_id` | Python, lúc INSERT | `created_by`. Giá trị được tính lại ở mỗi lần INSERT, vì truyền vào hàm chứ không phải kết quả của hàm |
| `server_default=func.now()` | DB (`DEFAULT now()` trong DDL) | `created_at`: dùng đồng hồ của DB |
| `onupdate=func.now()` | SQLAlchemy thêm vào mỗi UPDATE | `updated_at`, `updated_by` |

Mọi mốc thời gian đều lấy từ đồng hồ của DB (`func.now()`), kể cả `deleted_at`. Đồng hồ của server app có thể lệch so với DB.

### Session: unit of work, identity map

- **Session** gom các thay đổi lại và gửi xuống DB khi `flush` hoặc `commit`.
- **Identity map:** trong một session, mỗi id chỉ tương ứng một object. `db.get(Model, id)` có thể trả object từ bộ nhớ **mà không chạy SELECT**. Vì vậy `repo.get()` phải tự kiểm tra `is_deleted`: bộ lọc soft delete nằm trên câu SELECT, nên không áp dụng khi không có câu SELECT nào.
- **`flush`:** gửi SQL xuống DB nhưng chưa commit. Sau flush đã có `id`, và các truy vấn khác trong cùng transaction thấy được dữ liệu mới.
- **`commit`:** kết thúc transaction.
- **`expire_on_commit`** (mặc định bật): sau commit, mọi thuộc tính bị đánh dấu cũ, và lần đọc tiếp theo sẽ SELECT lại. Do đó:
  - `BaseService._fresh` gọi `db.refresh(obj)` khi session còn mở, để response đọc được `created_at` sau khi `get_db` đã đóng session.
  - `TokenService` lưu `token_id` và `user_id` vào biến *trước* commit, và load user *sau* commit.
- **Autobegin:** câu SQL đầu tiên tự mở transaction. Request chỉ đọc không cần commit: khi `close()`, session tự rollback.

### Truy vấn kiểu 2.0

- `select(Model).where(...)` tạo câu lệnh.
- `db.scalars(stmt).all()` trả danh sách object. `db.scalar(stmt)` trả một giá trị.
- `filter_by(**kwargs)` lọc theo các cặp key=value, dùng cho `find_by` và `first_by`.
- Đếm khi phân trang: `select(func.count()).select_from(stmt.subquery())`. Câu đếm bọc lại đúng câu lọc, nên số đếm luôn khớp với bộ lọc, kể cả điều kiện soft delete.

### Global filter: `do_orm_execute` + `with_loader_criteria`

```python
@event.listens_for(Session, "do_orm_execute")
def _hide_soft_deleted(state):
    if state.is_select and not state.is_column_load and not state.is_relationship_load \
            and not state.execution_options.get("include_deleted", False):
        state.statement = state.statement.options(
            with_loader_criteria(SoftDeleteMixin, lambda cls: cls.del_flag == DelFlag.OFF, include_aliases=True))
```

- **Là gì:** một hook chạy trước mọi câu lệnh ORM. Nó gắn điều kiện `del_flag = 0` vào **mọi entity** kế thừa `SoftDeleteMixin` xuất hiện trong câu SELECT, kể cả qua join và alias.
- Câu lazy load (`is_relationship_load`) đã tự mang theo điều kiện từ câu gốc, nên không gắn lại lần nữa.
- `execution_options(include_deleted=True)` là cách bỏ bộ lọc, tương đương `withTrashed()`.
- Tương đương **global scope** của Eloquent.

### Engine và connection pool

| Cấu hình | Ở đâu | Vì sao |
|---|---|---|
| `pool_pre_ping=True` | `app/database.py` | kiểm tra kết nối trước khi dùng. MySQL tự đóng kết nối nhàn rỗi (`wait_timeout`), không ping thì gặp lỗi "MySQL server has gone away" |
| `StaticPool` | `tests/test_api.py` | mọi thread dùng chung **một** kết nối. SQLite `sqlite://` in-memory mở kết nối mới là ra một DB rỗng mới |
| `check_same_thread=False` | test | route sync chạy ở thread khác thread đã tạo kết nối |
| `NullPool` | `migrations/env.py` | migration chạy một lần rồi thoát, không cần giữ pool |

---

## 6. Transaction và savepoint

### ACID, commit và rollback

Transaction gom nhiều câu lệnh thành một khối "tất cả hoặc không gì cả". Ví dụ seeder chạy trong một transaction: một seeder lỗi thì DB không thay đổi gì.

### Savepoint

`SAVEPOINT sp1` đặt một mốc bên trong transaction. `ROLLBACK TO sp1` chỉ huỷ phần sau mốc đó, còn `RELEASE sp1` giữ lại phần đó. SQLAlchemy dùng savepoint qua `db.begin_nested()`.

### `transaction()` lồng nhau

```
transaction (depth 0)         → lớp ngoài: commit / rollback thật
  service.create
    transaction (depth 1)     → SAVEPOINT; lỗi → ROLLBACK TO SAVEPOINT rồi raise tiếp
```

- Độ sâu lồng nhau được lưu trong `db.info["tx_depth"]`. Mỗi session có một dict `info` riêng, nên các request không ảnh hưởng nhau.
- Đây chính là cách Laravel xử lý `DB::transaction()` lồng nhau.
- Lợi ích: service gọi lẻ thì tự commit, nằm trong transaction lớn hơn thì không commit sớm. Nhờ vậy service không phải biết nó đang được gọi từ đâu.

### Bẫy của pysqlite

Driver `sqlite3` của Python (ở chế độ legacy) không mở `BEGIN` trước `SAVEPOINT`. Khi đó `RELEASE` thực sự **commit** luôn dữ liệu. Engine test đặt `connect_args={"autocommit": False}` (Python 3.12+) để driver mở transaction thật và savepoint hoạt động như MySQL.

### Race condition khi kiểm tra rồi mới ghi

Logic kiểm tra trùng email rồi mới INSERT có khoảng hở: hai request đến cùng lúc đều kiểm tra thấy "chưa có", rồi cả hai cùng INSERT. Chỉ **unique constraint** trong DB mới chặn được hoàn toàn. Dự án chủ động bỏ unique index để email của user đã soft delete được đăng ký lại, và chấp nhận khoảng hở này (cách sửa có ghi trong README).

---

## 7. Kiến trúc và design pattern

### Kiến trúc phân lớp

```
routes (HTTP)  →  services (nghiệp vụ, transaction)  →  repositories (truy vấn)  →  models (bảng)
                     ↕ schemas (DTO vào/ra)
```

- Lớp dưới không biết lớp trên. Repository không biết HTTP, model không biết service.
- Khác Laravel ở chỗ Eloquent model vừa là dữ liệu vừa tự truy vấn (Active Record). Ở đây model chỉ mô tả bảng, còn truy vấn nằm ở repository.

### Các pattern

| Pattern | Ở đâu | Ý nghĩa |
|---|---|---|
| **Repository** | `BaseRepository` | gom truy vấn của một model vào một chỗ, dễ thay hoặc giả lập khi test |
| **Service layer** | `BaseService` | chỗ đặt nghiệp vụ, không để lẫn trong route |
| **DTO** | `schemas/` | tách dữ liệu vào/ra khỏi model DB, client chỉ thấy field được khai báo |
| **Unit of Work** | Session SQLAlchemy | gom thay đổi và commit một lần |
| **Template Method** (hook) | `_before_create`, `_before_update`, `_filter` | class cha giữ khung xử lý, class con chỉ ghi đè bước cần đổi |
| **Strategy** | `Storage` → `LocalStorage` / `S3Storage` | đổi backend lưu file bằng cấu hình, code nghiệp vụ không đổi |
| **Dependency Injection** | `Depends` | route khai báo thứ mình cần, framework tạo và truyền vào |
| **Singleton** (qua cache) | `get_storage()` với `lru_cache` | một client S3 dùng cho cả app |
| **Mixin** | `SoftDeleteMixin` | ghép tính năng vào model nào cần |

### Soft delete và audit column

- **Soft delete:** đánh dấu `del_flag = 1` thay vì DELETE, nên khôi phục được và còn lịch sử. Đổi lại, mọi truy vấn phải lọc theo cờ (đã tự động hoá), và unique constraint bị ảnh hưởng (xem mục 6).
- **Audit column:** `created_*`, `updated_*`, `deleted_*` ghi lại ai làm gì, khi nào.

### Mass assignment

Truyền thẳng dữ liệu của client vào model có thể ghi vào cột không được phép, ví dụ client gửi `del_flag: 1` để xoá dòng. Dự án phòng bằng hai lớp:

1. Schema Pydantic: whitelist thật, chỉ field đã khai báo mới đi vào (vai trò của `$fillable`).
2. `_check_keys` trong repository: chặn các cột hệ thống, là lớp chặn cuối cùng.

### Phân trang ổn định (tie-break)

Sắp xếp theo `age` khi nhiều dòng cùng tuổi thì thứ tự giữa các dòng đó không cố định. Hai trang liên tiếp có thể lặp hoặc sót dòng. Thêm `id` làm khoá sắp xếp phụ thì thứ tự luôn xác định.

### Whitelist cột sort

`sort` đến từ client. Chỉ chấp nhận cột nằm trong `sortable`, giá trị khác thì quay về `id`. Nhờ vậy client không sort được theo `password_hash` và không chèn được biểu thức lạ.

### YAGNI

Không viết trước thứ chưa cần: không refresh token, không Faker, không abilities. Ghi chú `ponytail:` trong code đánh dấu những chỗ cố ý làm đơn giản, kèm giới hạn và hướng nâng cấp.

---

## 8. Xác thực

### Stateless và stateful

| | Stateless (JWT) | Stateful (opaque token, session) |
|---|---|---|
| Kiểm tra token | xác minh chữ ký, không tra DB | tra DB |
| Thu hồi ngay | **không** được, phải chờ token hết hạn | được, xoá dòng là xong |
| Khi nào hợp | nhiều service xác minh token mà không truy cập DB auth | một app, một DB |

**Quy luật:** muốn thu hồi tức thì thì server phải nhớ trạng thái, tức là không thể stateless hoàn toàn.

### JWT và refresh token

- JWT gồm `header.payload.signature`. Server ký bằng secret, khi nhận lại thì kiểm tra chữ ký và `exp`. Thuật toán phải cố định khi verify (`algorithms=["HS256"]`), không tin trường `alg` trong chính token.
- JWT không thu hồi được, nên phải sống ngắn (khoảng 15 phút), và cần thêm **refresh token** (lưu DB, thu hồi được) để xin access token mới. Mô hình lai này là cách OAuth2 thường làm: đường gọi API là stateless, còn đường refresh là stateful.
- `token_version` (hoặc `SecurityStamp` của ASP.NET): token mang số version, đổi mật khẩu thì tăng số. Cách này giết mọi token cùng lúc, nhưng không thu hồi riêng được một thiết bị.

### Vì sao dự án chọn opaque token kiểu Sanctum

Dự án vốn đã tra DB ở mỗi request (để chặn user bị xoá hoặc bị khoá), nên lợi ích stateless của JWT không còn. Opaque token cho kết quả:

- Logout và đổi mật khẩu có hiệu lực ngay, không có khoảng hở.
- Logout được riêng từng thiết bị.
- Không cần refresh token, `token_version` hay secret để ký.

### Định dạng `{id}|{random}`

`id` giúp tìm đúng dòng bằng khoá chính, còn phần ngẫu nhiên được so sánh bằng hash. Đây là định dạng của Sanctum.

---

## 9. Bảo mật

| Kỹ thuật | Ở đâu | Chống lại |
|---|---|---|
| **scrypt** + salt ngẫu nhiên | `hash_password` | lộ DB thì không dò ngược được mật khẩu. scrypt chậm và tốn RAM có chủ đích, nên brute force đắt. Salt khiến hai mật khẩu giống nhau có hash khác nhau |
| **sha256** cho token | `hash_token` | token có 256 bit ngẫu nhiên, không dò được, nên không cần hàm chậm. Mật khẩu do người đặt (dễ đoán) thì phải dùng scrypt |
| **So sánh thời gian hằng số** (`hmac.compare_digest`) | verify mật khẩu, token | timing attack: phép so sánh `==` dừng ở byte sai đầu tiên, đo thời gian phản hồi là đoán dần được |
| **Dummy hash** | `UserService.login` | email không tồn tại vẫn chạy scrypt, nên thời gian phản hồi không lộ email nào đã đăng ký |
| **Một câu báo lỗi chung** | login | không cho biết sai email hay sai mật khẩu, nên không dò được tài khoản |
| **`secrets`** thay vì `random` | token, mật khẩu seed | `random` đoán trước được, `secrets` dùng nguồn ngẫu nhiên của hệ điều hành. `random` chỉ dùng cho dữ liệu mẫu |
| **Không có mật khẩu hoặc secret mặc định** | `seed_admin_password` | một giá trị mặc định ai cũng biết là một cửa vào |
| **`WWW-Authenticate: Bearer`** trên 401 | `UnauthorizedError` | RFC 9110 yêu cầu response 401 có header này |
| **Log injection** (bỏ CR/LF) | `one_line()` | dữ liệu do client gửi chứa `\n` sẽ giả được một dòng log mới |
| **Không log query string** | handler 500 | query string có thể chứa token |
| **Không trả traceback cho client** | handler 500 | lộ cấu trúc bên trong |
| **Path traversal** | `clean_key`, `LocalStorage._path`, `_SAFE_NAME` trong log | `../../etc/passwd`: kiểm tra key và kiểm tra `resolve().is_relative_to(root)` |
| **Whitelist đuôi file** | `save_upload` | header `Content-Type` do client gửi, không tin được. Tên file mới dùng uuid, tên của client bị bỏ |
| **Giới hạn kích thước** (`read(max_bytes + 1)`) | `save_upload` | file khổng lồ làm tràn RAM |
| **Regex id token** | `_TOKEN_ID` | id quá lớn hoặc chữ số Unicode làm server trả 500 |
| **`.gitignore`** cho `.env`, `.env.*` | | secret bị đưa lên Git |

---

## 10. Logging

- **Cây logger:** `logging.getLogger(__name__)` trong `app/services/user.py` cho logger tên `app.services.user`. Record đi ngược lên logger cha `app`, nơi `setup_logging()` gắn handler. Vì vậy chỉ cần gắn handler **một lần**.
- **Handler và Formatter:** Handler quyết định log ghi vào đâu (`DailyFolderHandler` tự viết: thư mục theo ngày, file theo mức). Formatter quyết định định dạng dòng log.
- **`extra`:** `logger.info("...", extra={"log_file": "payment"})` gắn thuộc tính `record.log_file` vào LogRecord. Handler đọc thuộc tính này để chọn file. Tương đương `Log::channel('payment')`.
- **`exc_info`:** đính kèm traceback đầy đủ, gồm cả frame của thư viện, vì nguyên nhân gốc thường nằm trong đó. `logger.exception()` là `logger.error()` có sẵn `exc_info`.
- **`handleError`:** lỗi khi ghi log (đầy đĩa...) không được làm sập request.

---

## 11. Lưu file và S3

- **Object storage:** S3 lưu theo *key* (`avatars/2026/12/uuid.png`), không có thư mục thật. Dấu `/` chỉ là quy ước đặt tên.
- **API tương thích S3:** MinIO, Cloudflare R2, DigitalOcean Spaces dùng cùng API. Đổi `endpoint_url` là chuyển được.
- **Presigned URL:** URL có chữ ký và thời hạn, cho phép tải file trong bucket private mà không cần lộ access key.
- **Key theo `năm/tháng/uuid`:** không trùng tên, không cần biết tên gốc của file, và không dồn hàng triệu file vào một thư mục.
- **Local storage chỉ hợp với một server:** chạy nhiều server thì server B không thấy file do server A lưu.
- **boto3 là thư viện blocking:** trong code async phải gọi qua `run_in_threadpool`.
- **Lưu key, không lưu URL vào DB:** URL thay đổi theo driver, theo CDN, và presigned URL có hạn dùng.

---

## 12. Migration (Alembic)

- **Revision chain:** mỗi migration có `revision` (id) và `down_revision` (migration cha), tạo thành một chuỗi. Bảng `alembic_version` trong DB lưu revision hiện tại.
- **`upgrade` và `downgrade`:** chạy tới hoặc lùi theo chuỗi. Viết `downgrade` cho mọi migration để rollback được.
- **Autogenerate:** so sánh `Base.metadata` với DB đang kết nối và sinh bản nháp. Giới hạn:
  - Không phân biệt *đổi tên* với *xoá rồi thêm* cột, nên dễ mất dữ liệu nếu không đọc lại.
  - Sinh SQL theo dialect của DB đang kết nối. Migration đầu sinh trên SQLite ra `(CURRENT_TIMESTAMP)` và phải sửa tay thành `sa.func.now()`.
- **Offline mode** (`alembic upgrade head --sql`): in ra SQL mà không cần kết nối DB. Dùng để xem trước DDL cho MySQL.
- **`alembic check`:** báo lỗi nếu model và migration lệch nhau. Test dùng lệnh này để bắt trường hợp quên tạo migration.
- **`DEFAULT (now())`** là *expression default*, cần MySQL 8.0.13+.

---

## 13. Kiểm thử

| Kỹ thuật | Ở đâu | Ý nghĩa |
|---|---|---|
| **Fixture** (`@pytest.fixture`) | `client`, `make_session` | chuẩn bị môi trường cho mỗi test. Mỗi test có DB riêng, sạch |
| **`conftest.py`** | `tests/` | chạy trước mọi test. Ở đây dùng để chuyển log và storage vào thư mục tạm |
| **`monkeypatch`** | `token_expire_minutes = -1` | đổi tạm cấu hình trong một test, tự trả lại sau test |
| **`dependency_overrides`** | `get_db` | thay DB thật bằng SQLite in-memory |
| **`TestClient`** | `test_api.py` | gọi HTTP vào app mà không cần chạy server |
| **moto** (`mock_aws`) | `test_storage.py` | giả lập S3 trong bộ nhớ, không cần tài khoản AWS |
| **Capture SQL** (`before_cursor_execute`) | `test_repository.py` | kiểm tra câu SQL thật được sinh ra, vd câu đếm có lọc `del_flag` |
| **Subprocess** | `test_migrations.py` | chạy `alembic` trong process sạch, vì test khác đã đăng ký thêm bảng tạm vào `Base.metadata` |
| **Mutation check** | trong lúc phát triển | cố ý phá code (bỏ so hash, bỏ savepoint...) và xác nhận có test fail. Một test không bao giờ fail thì không chứng minh được gì |
| **End-to-end** | chạy thủ công | uvicorn thật, MySQL thật, dữ liệu seed, gọi HTTP rồi đối chiếu với DB |

**SQLite trong test, MySQL khi chạy thật:** SQLite nhanh và không cần cài, nhưng khác MySQL về kiểu dữ liệu, múi giờ và savepoint (mục 6). Vì vậy vẫn cần chạy end-to-end trên MySQL.

---

## 14. Git

- **`.gitignore`:** `.env` và `.env.*` (giữ `.env.example` bằng `!.env.example`), `.venv/`, `__pycache__/`, `storage/`.
- **`git commit --amend --reset-author`:** viết lại commit cuối với tác giả mới, nội dung giữ nguyên. Commit nhận hash mới.
- **`--force-with-lease`:** chỉ force push khi remote vẫn đang ở commit mình biết. Nếu ai đó đã push thêm thì lệnh dừng lại, không đè mất commit của họ. An toàn hơn `--force`.
- **`git config --local`:** cấu hình chỉ cho repo hiện tại, không đổi cấu hình global.
