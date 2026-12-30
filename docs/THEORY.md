# Lý thuyết dùng trong dự án

Ghi chú các khái niệm mà code trong dự án dựa vào. Mỗi mục có ba phần:

- **Là gì:** định nghĩa ngắn.
- **Dùng ở đâu:** file và đoạn code cụ thể trong dự án.
- **Để làm gì:** vấn đề nó giải quyết, và nếu bỏ đi thì hỏng chỗ nào.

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

Mỗi mục có ví dụ lấy từ code của dự án và cách viết tương đương bên PHP/Laravel. Cuối mỗi mục là phần **Nếu không có**: chuyện gì xảy ra khi bỏ nó đi.

### Package và `__init__.py`

```python
# app/models/__init__.py
from app.models.access_token import AccessToken
from app.models.student import Student
from app.models.user import User
```

- **Là gì:** module là một file `.py`. Package là một thư mục chứa nhiều module và có file `__init__.py`. Python chạy `__init__.py` một lần, vào lần đầu package được import. Tương đương PHP: namespace cộng autoload của Composer. Khác ở chỗ Python không tự nạp class: file nào không được import thì code trong file đó không chạy.
- **Dùng ở đâu:**
  - [app/models/\_\_init\_\_.py](../app/models/__init__.py) import mọi model.
  - [app/seeders/\_\_init\_\_.py](../app/seeders/__init__.py) chứa `SEEDERS` và hàm `seed()`.
- **Để làm gì:**
  - Gom các model về một chỗ: `import app.models` là đủ để mọi bảng được đăng ký vào `Base.metadata`. Alembic, `create_all` trong test và `ForeignKey("users.id")` đều cần điều này.
  - Cho phép import ngắn: `from app.models import User` thay vì `from app.models.user import User`.
- **Nếu không có:** thêm model mới mà quên import vào `__init__.py` thì Alembic không sinh bảng, còn foreign key tới bảng đó báo `NoReferencedTableError`.

### `__main__.py`, `if __name__ == "__main__"`, `sys.argv`, `sys.exit`

```python
# app/seeders/__main__.py
if __name__ == "__main__":
    try:
        with SessionLocal() as db:
            seed(db, sys.argv[1:])
    except ValueError as exc:
        sys.exit(str(exc))
```

- **Là gì:**
  - `python -m app.seeders` chạy file `app/seeders/__main__.py` như một script, với gốc dự án nằm trong `sys.path`.
  - `__name__` là tên của module hiện tại. Khi file được chạy trực tiếp, `__name__` có giá trị `"__main__"`. Khi file bị import, `__name__` là tên module.
  - `sys.argv` là danh sách tham số dòng lệnh, giống `$argv` của PHP. `sys.argv[0]` là tên script, nên `[1:]` lấy phần còn lại.
  - `sys.exit("thông báo")` in thông báo ra stderr rồi thoát với mã 1.
- **Dùng ở đâu:** [app/seeders/\_\_main\_\_.py](../app/seeders/__main__.py), đóng vai trò `php artisan db:seed`.
- **Để làm gì:**
  - `-m` cho script import được `app.database`, `app.services`... như mọi module khác.
  - `if __name__ == "__main__"` bảo đảm import file này (vd trong test) không vô tình chạy seeder.
  - `sys.exit` trả mã lỗi khác 0. CI hoặc script deploy nhờ đó biết lệnh seed đã thất bại, và người dùng thấy một dòng lỗi gọn thay vì cả traceback.
- **Nếu không có:** chạy `python app/seeders/__main__.py` thì Python lấy `app/seeders/` làm gốc, và `import app` báo `ModuleNotFoundError`.

### Type hint, `X | None`, `type[...]`

```python
def get(self, id: int, include_deleted: bool = False) -> ModelT | None: ...
model: type[ModelT]
```

- **Là gì:** chú thích kiểu cho tham số, giá trị trả về và thuộc tính. Giống type declaration của PHP 8, nhưng Python **không kiểm tra lúc chạy**. Chỉ IDE và mypy đọc chúng.
  - `X | None`: giá trị là `X` hoặc `None`, giống `?X` của PHP.
  - `type[ModelT]`: bản thân *class*, không phải object. `self.model` là `Student`, không phải `Student(...)`. Giống `class-string<T>` trong PHPDoc.
- **Dùng ở đâu:** mọi hàm trong dự án.
- **Để làm gì:**
  - IDE gợi ý đúng thuộc tính và báo lỗi gõ sai trước khi chạy.
  - Đọc chữ ký hàm là biết cách dùng: `-> ModelT | None` nói rõ hàm có thể trả `None`, và người gọi phải kiểm tra.
  - Với FastAPI và Pydantic, type hint **chính là cấu hình**: `data: StudentCreate` là lệnh validate body, `-> StudentOut` là lệnh lọc response (mục 3).
- **Nếu không có:** code vẫn chạy. Nhưng FastAPI không biết validate gì, còn IDE không gợi ý được gì.

### `Generic` và `TypeVar`

```python
ModelT = TypeVar("ModelT", bound=BaseModel)

class BaseRepository(Generic[ModelT]):
    def get(self, id: int) -> ModelT | None: ...

class StudentRepository(BaseRepository[Student]): ...
```

- **Là gì:**
  - `TypeVar` là một "biến kiểu": chỗ trống sẽ được điền bằng một kiểu cụ thể.
  - `bound=BaseModel` giới hạn chỗ trống đó chỉ nhận class con của `BaseModel`.
  - `Generic[ModelT]` khai báo class nhận tham số kiểu. `BaseRepository[Student]` điền `Student` vào chỗ trống.

  PHP không có generic thật, gần nhất là `@template T` trong PHPDoc. Java/TypeScript viết là `BaseRepository<T>`.
- **Dùng ở đâu:** `BaseRepository`, `BaseService`, `Page` trong repository, `PageOut` trong schema.
- **Để làm gì:** viết CRUD **một lần** cho mọi model mà vẫn giữ đúng kiểu. `StudentRepository(db).get(1)` được biết là trả `Student | None`, nên IDE gợi ý `.age`. `bound=` chặn nhầm kiểu: `BaseRepository[str]` bị mypy báo lỗi.
- **Nếu không có:** `get()` chỉ trả được kiểu chung `BaseModel`. Mỗi lần dùng phải ép kiểu, hoặc mất gợi ý `.age`, `.name`.

### `Annotated`

```python
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_auth_user)]

def me(user: CurrentUser) -> UserOut: ...
```

- **Là gì:** `Annotated[Kiểu, metadata]` gắn thêm thông tin vào một kiểu mà không đổi kiểu đó. Phần `Kiểu` dành cho IDE. Phần `metadata` dành cho thư viện đọc lúc chạy, ở đây là FastAPI đọc `Depends(...)`. Gần với attribute `#[...]` của PHP 8 gắn lên tham số.
- **Dùng ở đâu:** [app/api/deps.py](../app/api/deps.py) (`DbSession`, `CurrentUser`, `provide()`); `Service` ở đầu mỗi router.
- **Để làm gì:**
  - Định nghĩa dependency **một lần**, đặt tên, rồi dùng ở mọi route.
  - Sửa cách lấy dependency chỉ ở một dòng.
  - IDE vẫn biết `user` có kiểu `User`.
- **Nếu không có:** route nào cũng phải viết `user: User = Depends(get_auth_user)`. Ở chỗ nào gõ nhầm thì dễ ra một dependency khác mà không ai để ý.

### `ClassVar` và class attribute làm cấu hình

```python
class StudentRepository(BaseRepository[Student]):
    model = Student
    sortable = ("id", "name", "age", "created_at")

class StudentService(BaseService[Student]):
    repository_class = StudentRepository
```

- **Là gì:**
  - Class attribute là biến khai báo ngay trong thân class, dùng chung cho mọi instance. Giống thuộc tính `protected $table` khai báo sẵn giá trị trong PHP.
  - `ClassVar[...]` nói với type checker rằng đây là thuộc tính *của class*, không phải dữ liệu riêng của từng object.
- **Dùng ở đâu:** `model`, `sortable` trong repository; `repository_class` trong service.
- **Để làm gì:** class con chỉ **khai báo**, code dùng chung nằm ở class cha. `paginate()` đọc `self.sortable`, `BaseService.__init__` đọc `self.repository_class`. Tạo một module mới chỉ cần vài dòng, giống `$table`, `$fillable` của Eloquent.
- **Nếu không có:** mỗi repository phải override `paginate()` chỉ để đổi danh sách cột, và mỗi service phải tự viết `__init__`.

### `**kwargs`, `getattr`

```python
def find_by(self, **filters: Any) -> Sequence[ModelT]:
    return self.db.scalars(select(self.model).filter_by(**filters)).all()

column = getattr(self.model, sort if sort in self.sortable else "id")
```

- **Là gì:**
  - `**filters` khi *khai báo* hàm: gom mọi tham số dạng `tên=giá_trị` thành một dict. `find_by(email="a@b.co", is_active=True)` cho `filters = {"email": ..., "is_active": ...}`.
  - `**filters` khi *gọi* hàm: làm ngược lại, trải dict ra thành tham số. Giống `...$args` của PHP 8 với mảng có key.
  - `getattr(obj, "tên")` đọc thuộc tính bằng tên dạng chuỗi, giống `$obj->{$name}` của PHP. `getattr(obj, "tên", mặc_định)` trả `mặc_định` khi thuộc tính không tồn tại.
- **Dùng ở đâu:**
  - `find_by`, `first_by`, `count`, `create` (`self.model(**data)`) trong [app/repositories/base.py](../app/repositories/base.py).
  - `getattr` lấy cột sort trong `paginate()`, kiểm tra `is_deleted` trong `get()`, đọc `log_file` trong log handler.
- **Để làm gì:**
  - Một hàm lọc theo cột bất kỳ, không phải viết `find_by_email`, `find_by_name`...
  - `sort=age` từ query string thành cột `Student.age`.
  - `getattr(obj, "is_deleted", False)` để `get()` chạy được cho cả model không có soft delete (không có thuộc tính đó).
- **Nếu không có:** phải viết `if sort == "age": ... elif sort == "name": ...` cho từng cột và từng model.

### `frozenset`

```python
PROTECTED_COLUMNS = frozenset({"id", "created_at", "created_by", "updated_at", "updated_by", "del_flag", ...})
```

- **Là gì:** tập hợp (set) không sửa được sau khi tạo. Kiểm tra `x in tập_hợp` nhanh, không phụ thuộc số phần tử.
- **Dùng ở đâu:** `PROTECTED_COLUMNS` trong [app/repositories/base.py](../app/repositories/base.py), dùng bởi `_check_keys`.
- **Để làm gì:** danh sách cột hệ thống mà client không được ghi. Dùng `frozenset` thì không đoạn code nào lỡ tay `.add()` hay `.remove()` làm hỏng hàng rào bảo vệ này lúc chạy.
- **Nếu không có:** dùng `set` thường vẫn chạy, nhưng một hằng số an ninh lại có thể bị sửa từ bất kỳ đâu.

### `@dataclass`

```python
@dataclass
class Page(Generic[ModelT]):
    items: Sequence[ModelT]
    total: int
    page: int
    size: int
```

- **Là gì:** decorator tự sinh `__init__`, `__repr__`, `__eq__` từ các field khai báo. Giống constructor property promotion của PHP 8 (`public function __construct(public array $items, public int $total)`).
- **Dùng ở đâu:** `Page` trong [app/repositories/base.py](../app/repositories/base.py), kết quả trả về của `paginate()`.
- **Để làm gì:** `paginate()` cần trả về 4 giá trị cùng lúc. Dataclass cho phép truy cập theo tên (`page.total`), rõ hơn tuple (`result[1]`) và không phải tự viết `__init__`. Repository không phụ thuộc Pydantic, nên dùng dataclass thay vì schema. FastAPI chuyển `Page` sang `PageOut` nhờ `from_attributes`.
- **Nếu không có:** phải tự viết constructor 4 tham số, hoặc trả tuple và nhớ vị trí từng giá trị.

### `IntEnum`

```python
class DelFlag(IntEnum):
    OFF = 0
    ON = 1
```

- **Là gì:** enum mà mỗi giá trị cũng là một số nguyên, so sánh được trực tiếp với số (`DelFlag.ON == 1` là `True`). Giống backed enum của PHP 8.1 (`enum DelFlag: int`), nhưng không cần gọi `->value`.
- **Dùng ở đâu:** cột `del_flag`, `is_deleted` và bộ lọc soft delete trong [app/models/base.py](../app/models/base.py).
- **Để làm gì:**
  - Code đọc ra nghĩa: `del_flag == DelFlag.ON` thay vì `== 1`.
  - Gõ sai (`DelFlag.ONN`) thì báo lỗi ngay.
  - DB vẫn lưu 0/1 như quy ước của dự án Laravel cũ.
- **Nếu không có:** "magic number" `0`, `1` rải rác khắp code. Người đọc phải đoán `1` nghĩa là đã xoá hay chưa.

### `ABC` và `@abstractmethod`

```python
class Storage(ABC):
    @abstractmethod
    def save(self, key: str, data: bytes, content_type: str | None = None) -> str: ...
    @abstractmethod
    def url(self, key: str, expires: int = 3600) -> str: ...

class LocalStorage(Storage): ...
class S3Storage(Storage): ...
```

- **Là gì:** `ABC` biến class thành abstract class. Method có `@abstractmethod` bắt buộc class con phải viết lại. Class con còn thiếu method thì khởi tạo sẽ báo `TypeError`. Giống `abstract class` / `interface` của PHP. Dấu `...` là thân hàm rỗng.
- **Dùng ở đâu:** `Storage` trong [app/core/storage.py](../app/core/storage.py).
- **Để làm gì:** định nghĩa **hợp đồng** chung cho `LocalStorage` và `S3Storage`. Code upload gọi `storage.save(...)` mà không biết backend nào đứng sau, giống `Storage::disk()` của Laravel. Viết thêm backend mà quên một method thì lỗi xuất hiện khi app khởi động, không đợi tới lúc user bấm tải file.
- **Nếu không có:** backend thiếu `url()` vẫn khởi tạo được, và chỉ báo `AttributeError` vào đúng lúc có người gọi `url()` trên production.

### `@property`

```python
@property
def is_deleted(self) -> bool:
    return self.del_flag == DelFlag.ON
```

- **Là gì:** biến method thành thuộc tính chỉ đọc. Gọi `obj.is_deleted`, không có `()`. Giống accessor của Eloquent (`getIsDeletedAttribute`).
- **Dùng ở đâu:**
  - `SoftDeleteMixin.is_deleted` trong [app/models/base.py](../app/models/base.py).
  - `BaseRepository.soft_deletes` (model có soft delete không).
- **Để làm gì:** che chi tiết cài đặt. Nơi gọi chỉ hỏi "đã xoá chưa?", không cần biết "đã xoá" nghĩa là `del_flag == 1`. Đổi quy ước (vd sang `deleted_at IS NOT NULL`) chỉ sửa một chỗ.
- **Nếu không có:** biểu thức `obj.del_flag == DelFlag.ON` lặp lại ở nhiều nơi, và đổi quy ước phải sửa từng nơi.

### Context manager (`with`) và `@contextmanager`

```python
@contextmanager
def transaction(db):
    try:
        yield db          # thân khối `with` chạy tại đây
        db.commit()
    except BaseException:
        db.rollback()
        raise

with transaction(db):
    ...
```

- **Là gì:** đối tượng dùng được với `with`, gồm code chạy khi vào khối và code chạy khi ra khối. Phần ra khối **luôn chạy**, kể cả khi trong khối có exception. `@contextmanager` cho phép viết context manager bằng một hàm có `yield`: trước `yield` là lúc vào, sau `yield` là lúc ra. Giống `DB::transaction(function () { ... })` của Laravel, nhưng không phải bọc code vào closure.
- **Dùng ở đâu:**
  - `transaction()` trong [app/database.py](../app/database.py).
  - `with SessionLocal() as db` trong seeder và test: tự đóng session.
  - `with path.open("a")` trong log handler: tự đóng file.
- **Để làm gì:** việc dọn dẹp (rollback, đóng session, đóng file) luôn xảy ra, không phụ thuộc vào việc người viết có nhớ hay không. Khối `with` còn cho thấy rõ phạm vi transaction: thao tác nào nằm trong khối thì thuộc transaction đó.
- **Nếu không có:** gọi `db.commit()` ở cuối hàm thì exception ở giữa bỏ qua bước rollback, và transaction treo cho tới khi session đóng. Mở file mà không đóng thì rò file handle.

### Generator (`yield`) làm dependency

```python
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

- **Là gì:** hàm có `yield` là một generator. Hàm chạy tới `yield`, trả giá trị ra, **tạm dừng**, rồi chạy tiếp phần sau khi được gọi lại. FastAPI dùng cơ chế này: chạy tới `yield` khi request bắt đầu, đưa `db` cho route, rồi chạy `finally` khi request kết thúc. PHP cũng có `yield`, nhưng Laravel không dùng nó cho DI.
- **Dùng ở đâu:** `get_db` trong [app/database.py](../app/database.py).
- **Để làm gì:** mỗi request có đúng một session, và session **luôn được đóng**, kể cả khi route lỗi. Kết nối nhờ đó được trả lại pool.
- **Nếu không có:** dùng `return db` thì không có chỗ đóng session. Pool cạn dần, rồi request mới bị treo chờ kết nối.

### `ContextVar`

```python
current_user_id: ContextVar[int | None] = ContextVar("current_user_id", default=None)

current_user_id.set(user.id)   # get_auth_user
current_user_id.get()          # get_current_user_id(), dùng làm default cho created_by
```

- **Là gì:** biến khai báo toàn cục nhưng có giá trị **riêng cho từng context**. Mỗi request chạy trong một asyncio task với context riêng, nên giá trị của request A không lẫn sang request B. PHP không cần thứ này, vì mỗi request PHP-FPM chạy trong một tiến trình riêng, còn biến tĩnh tự reset sau mỗi request.
- **Dùng ở đâu:**
  - Ghi: `get_auth_user` sau khi xác thực.
  - Đọc: default của `created_by` và `updated_by` trong `BaseModel`, `deleted_by` trong `BaseRepository.delete`, `user=` trong log lỗi 500.
- **Để làm gì:** model và repository cần biết **ai đang thao tác** mà không phải truyền `user_id` qua mọi hàm. Đây là cách Python làm thứ Laravel làm bằng `Auth::id()`.
- **Nếu không có:**
  - Truyền `user_id` qua mọi tầng thì chữ ký hàm nào cũng dài thêm.
  - Dùng biến toàn cục thường thì **sai dữ liệu**: hai request chạy song song ghi đè giá trị của nhau, và `created_by` của request A có thể thành id của user B.
- **Bẫy:** gán trong hàm `def` (sync) thì giá trị bị mất, xem [mục 2](#contextvar-qua-thread-vì-sao-dependency-xác-thực-phải-async).

### `functools.lru_cache`

```python
@lru_cache
def get_storage() -> Storage:
    if settings.storage_driver == "s3":
        return S3Storage(...)
    return LocalStorage(...)
```

- **Là gì:** decorator nhớ kết quả của hàm theo tham số. Lần gọi sau với cùng tham số trả lại kết quả cũ, hàm không chạy lại. Hàm không có tham số thì chỉ chạy đúng một lần. Giống `$this->app->singleton(...)` trong service container của Laravel.
- **Dùng ở đâu:** `get_storage()` trong [app/core/storage.py](../app/core/storage.py).
- **Để làm gì:** cả app dùng chung **một** client S3, mà không phải viết class singleton.
- **Nếu không có:** mỗi lần upload lại tạo một client mới: đọc lại credential, dựng lại connection pool HTTP.

### `secrets` và `re.compile`

```python
plain = secrets.token_urlsafe(32)                 # token
_TOKEN_ID = re.compile(r"\d{1,18}")               # kiểm tra id của token
```

- **Là gì:**
  - `secrets` sinh số ngẫu nhiên an toàn cho mật mã, lấy từ nguồn ngẫu nhiên của hệ điều hành. Giống `random_bytes()` / `Str::random()` của PHP. Module `random` thì đoán trước được, chỉ dùng cho dữ liệu mẫu.
  - `re.compile` biên dịch regex một lần, lúc import module, rồi dùng lại nhiều lần. `_TOKEN_ID.fullmatch(s)` yêu cầu **cả chuỗi** khớp, giống `preg_match('/^...$/')`.
- **Dùng ở đâu:**
  - `secrets`: token trong `TokenService`, mật khẩu admin seed, `_DUMMY_HASH`, email mẫu trong seeder.
  - `re.compile`: `_TOKEN_ID` (auth), `_EXT` (đuôi file upload), `_SAFE_NAME` (tên file log).
- **Để làm gì:** token không đoán được, và dữ liệu từ ngoài vào được kiểm tra đúng định dạng trước khi dùng.
- **Nếu không có:** dùng `random` cho token thì kẻ tấn công có thể suy ra token tiếp theo.

### `str.partition`, `str.removeprefix` và bẫy `isdigit`

```python
token_id, _, plain = raw.partition("|")                      # TokenService.authenticate
header.removeprefix("Bearer ").partition("|")                # tests/test_api.py
```

- **Là gì:**
  - `"12|abc".partition("|")` trả `("12", "|", "abc")`: tách tại dấu `|` **đầu tiên** và luôn trả đúng 3 phần. Không có `|` thì phần giữa là `""`. Gần với `explode('|', $s, 2)` của PHP, nhưng không bao giờ thiếu phần tử.
  - `"Bearer xyz".removeprefix("Bearer ")` trả `"xyz"`: bỏ tiền tố nếu có, không có thì giữ nguyên chuỗi.
  - `_` là quy ước đặt tên cho giá trị không dùng tới.
  - `"²".isdigit()` trả `True` (chữ số Unicode) trong khi `int("²")` báo `ValueError`.
- **Dùng ở đâu:**
  - `partition` trong `TokenService.authenticate` tách token `{id}|{random}`.
  - `removeprefix` trong test lấy token từ header `Authorization` để tra DB.
- **Để làm gì:**
  - Gỡ token gọn trong một dòng. Thiếu `|` thì phần giữa rỗng, từ chối ngay.
  - Kiểm tra id bằng `_TOKEN_ID` (tối đa 18 chữ số ASCII, vừa BIGINT) thay cho `isdigit`. Token rác như `²|...` trả 401 sạch.
- **Nếu không có:** dùng `isdigit` thì header `Bearer ²|x` làm server trả **500**. Lỗi này đã gặp thật khi test.

---

## 2. ASGI, async và threadpool

### Event loop

- **Là gì:** uvicorn chạy app trên **một** event loop. Event loop xử lý xen kẽ nhiều request: một hàm `async def` nhường quyền chạy cho request khác mỗi khi gặp `await`.
- **Dùng ở đâu:** toàn bộ app. Uvicorn là server ASGI, tương tự PHP-FPM, nhưng không chạy mỗi request trên một tiến trình riêng.
- **Để làm gì:** phục vụ nhiều request cùng lúc với ít tài nguyên. Đổi lại có một luật bắt buộc: **không chạy code blocking trong `async def`**. Truy vấn DB đồng bộ, gọi S3 bằng boto3 hay `time.sleep` không nhường event loop, nên trong lúc chờ, **mọi request khác bị treo**.

### FastAPI chạy hàm `def` trong threadpool

- **Là gì:** route hoặc dependency viết bằng `def` (không phải `async def`) được FastAPI tự đẩy sang một worker thread của anyio. Event loop vẫn rảnh để xử lý request khác.
- **Dùng ở đâu:**
  - Mọi route CRUD đều là `def`, vì SQLAlchemy ở đây chạy đồng bộ.
  - Trong hàm `async def`, các lời gọi blocking được bọc bằng `await run_in_threadpool(...)`:
    - `save_upload` gọi `storage.save` (S3)
    - `get_auth_user` gọi `TokenService.authenticate` (DB)
- **Để làm gì:** dùng thư viện đồng bộ (SQLAlchemy sync, boto3) mà không chặn event loop. Quy tắc chọn:

| Hàm có làm I/O blocking không? | Viết là |
|---|---|
| Có (DB sync, boto3, đọc file lớn) | `def`, hoặc `async def` + `run_in_threadpool` |
| Chỉ `await` thư viện async, hoặc tính toán nhẹ | `async def` |
| Cần **gán** ContextVar | bắt buộc `async def` (xem mục dưới) |

### ContextVar qua thread: vì sao dependency xác thực phải `async`

Kết quả thí nghiệm đã chạy:

| Dependency gán `uid` | Route đọc được |
|---|---|
| `def` (sync) | `None` |
| `async def` | giá trị đúng |

- **Là gì:** trước khi chạy một hàm sync trong thread, anyio chụp một **bản sao** context (`contextvars.copy_context()`) rồi chạy hàm trên bản sao đó. Đọc thì thấy đủ giá trị đã có. Ghi thì chỉ ghi vào bản sao, và bản sao bị bỏ khi hàm kết thúc.
- **Dùng ở đâu:** `get_auth_user` trong [app/api/deps.py](../app/api/deps.py).
- **Để làm gì:** `get_auth_user` phải là `async def` để `current_user_id.set()` ghi vào **context gốc** của request. Route sync chạy sau đó nhận một bản sao chụp *sau khi đã gán*, nên đọc được giá trị. Phần tra DB bên trong (blocking) vẫn đẩy sang thread bằng `run_in_threadpool`. Viết bằng `def` thì code vẫn chạy, không có lỗi nào, nhưng `created_by` luôn là `NULL`. Đây là lỗi im lặng: không có test riêng thì không ai phát hiện.

---

## 3. FastAPI

### Dependency Injection (`Depends`)

- **Là gì:** route khai báo những thứ nó cần trong tham số. FastAPI tự gọi các hàm dependency, truyền kết quả vào, và giải được chuỗi dependency phụ thuộc nhau (`provide(UserService)` cần `DbSession`, `DbSession` cần `get_db`).
- **Dùng ở đâu:** `DbSession`, `CurrentUser`, `provide()` trong [app/api/deps.py](../app/api/deps.py); `Service` ở đầu mỗi router.
- **Để làm gì:**
  - **Không lặp code khởi tạo:** route không tự mở session, tự kiểm tra token hay tự tạo service.
  - **Cache theo request:** trong một request, mỗi dependency chỉ chạy **một lần**. `get_auth_user` và service cùng cần `DbSession`, nên nhận **cùng một session**. Nhờ vậy user do auth load ra và dữ liệu service ghi nằm trong một transaction.
  - **Thay được khi test:** `app.dependency_overrides[get_db] = ...` thay DB thật bằng SQLite, không sửa code của app.

### `provide()`: tạo service từ session

```python
def provide(service_cls):
    def dependency(db: DbSession):
        return service_cls(db)
    return Depends(dependency)

Service = Annotated[UserService, provide(UserService)]
```

- **Là gì:** hàm sinh ra một dependency, tạo service với session của request hiện tại.
- **Dùng ở đâu:** đầu [users.py](../app/api/routes/users.py), [students.py](../app/api/routes/students.py).
- **Để làm gì:** mỗi router khỏi phải tự viết hàm `get_service`, mà service vẫn là class Python thường nhận `Session`. Seeder và test tạo service bằng `UserService(db)`, không cần FastAPI, và layer service không import FastAPI, đúng chiều phân lớp.

### `dependencies=[...]` trên router

- **Là gì:** danh sách dependency chạy trước mọi route trong router, dù route không nhận giá trị trả về.
- **Dùng ở đâu:** `app.include_router(students.router, ..., dependencies=protected)` trong [app/main.py](../app/main.py); route logout.
- **Để làm gì:** bảo vệ cả nhóm route bằng **một dòng**, giống `Route::middleware('auth:sanctum')->group(...)`. Không thể quên gắn auth cho một route mới thêm vào router đó.

### Khai báo request và response bằng type hint

- **Là gì:**
  - `def create(data: StudentCreate)`: FastAPI đọc body JSON và validate theo schema.
  - `-> StudentOut`: kiểu trả về được dùng làm *response model*.
  - `paging: Annotated[PageParams, Query()]`: cả một model Pydantic làm query string.
- **Dùng ở đâu:** mọi route.
- **Để làm gì:**
  - Body sai thì tự trả 422, route không cần một dòng validate nào.
  - Response đi qua `StudentOut` nên **chỉ field được khai báo mới ra ngoài**. `password_hash` không bao giờ lộ, kể cả khi route trả nguyên object `User`.
  - `PageParams` dùng chung, mọi endpoint danh sách có cùng tham số (`page`, `size`, `sort`, `direction`) và cùng giới hạn (`size` tối đa 100).
  - Swagger `/docs` tự sinh đúng tài liệu từ các khai báo này.

### Exception handler

- **Là gì:** `@app.exception_handler(AppError)` đăng ký một hàm chuyển exception thành response.
- **Dùng ở đâu:** `register_exception_handlers()` trong [app/core/exceptions.py](../app/core/exceptions.py).
- **Để làm gì:** code ở bất kỳ tầng nào (service, repository, dependency) chỉ cần `raise NotFoundError(...)`, không phải biết gì về HTTP. Mọi lỗi trả về **cùng một dạng** `{"detail": ...}`, nên frontend xử lý lỗi ở một chỗ. Handler cho `Exception` bắt lỗi lạ, ghi log đầy đủ và trả 500 chung chung.

### Vì sao không bật `debug=True`

- **Là gì:** khi `FastAPI(debug=True)`, Starlette tự trả trang traceback cho lỗi 500 **trước khi** handler `Exception` kịp chạy.
- **Dùng ở đâu:** [app/main.py](../app/main.py) tạo `FastAPI(title=...)` không có `debug`.
- **Để làm gì:** để lỗi 500 luôn đi qua handler và vào `error.log`. Phát hiện này đến từ chạy thật: bật debug thì lỗi xảy ra mà file log trống. Traceback vẫn in ra console của uvicorn khi dev.

### Middleware CORS

- **Là gì:** trình duyệt chặn JavaScript gọi API ở **origin khác** (khác domain, port hoặc http/https), trừ khi server trả header `Access-Control-Allow-*` cho phép. Với request "không đơn giản" (vd có header `Authorization`), trình duyệt gửi `OPTIONS` (*preflight*) để hỏi trước.
- **Dùng ở đâu:** [app/main.py](../app/main.py) gắn `CORSMiddleware` khi `CORS_ORIGINS` có giá trị.
- **Để làm gì:** cho frontend SPA (vd `http://localhost:3000`) gọi được API (`:8000`). Thiếu CORS thì frontend gọi API bị trình duyệt chặn, dù Postman vẫn gọi được.
  - Không bật `allow_credentials`, vì token gửi qua header chứ không qua cookie.
  - CORS **không phải** cơ chế bảo mật API: nó chỉ ràng buộc trình duyệt, còn curl bỏ qua hoàn toàn.
  - Giới hạn: response 500 không có header CORS, vì `ServerErrorMiddleware` nằm ngoài CORS, nên trình duyệt báo "CORS error" thay vì 500.

### `HTTPBearer(auto_error=False)`

- **Là gì:** dependency có sẵn của FastAPI, đọc header `Authorization: Bearer <token>`.
- **Dùng ở đâu:** `bearer` trong [app/api/deps.py](../app/api/deps.py).
- **Để làm gì:**
  - Tách phần token ra khỏi header.
  - Swagger hiện nút **Authorize** để dán token khi thử API.
  - `auto_error=False`: thiếu header thì trả `None` thay vì để FastAPI tự báo lỗi theo dạng riêng. Code tự raise `UnauthorizedError`, giữ mọi lỗi 401 cùng dạng `{"detail"}` và có header `WWW-Authenticate`.

### `request.state`

- **Là gì:** chỗ gắn dữ liệu tuỳ ý cho request hiện tại, sống tới hết request.
- **Dùng ở đâu:** `get_auth_user` ghi `request.state.token_id`, route `logout` đọc lại.
- **Để làm gì:** logout phải biết **token nào** đang dùng để xoá đúng dòng đó, tương đương `currentAccessToken()` của Sanctum. Dependency đã tìm ra token rồi, nên gắn id lại cho route dùng, không tra DB lần nữa.

### `StaticFiles`

- **Là gì:** ASGI app phục vụ file tĩnh từ một thư mục.
- **Dùng ở đâu:** `app.mount("/files", StaticFiles(directory="storage/app"))` khi `STORAGE_DRIVER=local`.
- **Để làm gì:** URL do `LocalStorage.url()` trả về (`/files/avatars/...`) tải được thật, tương tự `php artisan storage:link`. Khi dùng S3 thì không mount, vì file được tải thẳng từ S3.

---

## 4. Pydantic

### Bảng khái niệm

| Khái niệm | Là gì | Dùng ở đâu | Để làm gì |
|---|---|---|---|
| `BaseModel` (của Pydantic) | class dữ liệu tự validate khi khởi tạo | `BaseSchema` | làm DTO vào/ra. *Khác* `BaseModel` của SQLAlchemy trong `app/models/base.py` |
| `ConfigDict(from_attributes=True)` | cho phép đọc dữ liệu từ **thuộc tính object**, không chỉ từ dict | `BaseSchema` | route trả thẳng object SQLAlchemy, FastAPI tự chuyển qua `StudentOut`. Thiếu cấu hình này thì lỗi "Input should be a valid dictionary" |
| `Field(ge=, le=, max_length=, min_length=)` | ràng buộc giá trị | `age: int = Field(ge=0, le=150)` | chặn dữ liệu sai **trước khi** vào DB (tuổi âm, chuỗi dài hơn `VARCHAR(255)`), trả 422 rõ field nào sai thay vì 500 từ DB |
| `EmailStr` | kiểu chuỗi được kiểm tra định dạng email | `UserCreate.email` | không lưu email rác vào DB |
| `Literal["asc", "desc"]` | chỉ nhận đúng các giá trị liệt kê | `PageParams.direction` | client gửi `direction=up` thì 422, không lọt vào câu SQL |
| `Generic[T]` | schema nhận tham số kiểu | `PageOut[StudentOut]` | **một** schema phân trang cho mọi module, Swagger vẫn hiện đúng kiểu item |
| `model_dump()` | schema thành dict | `BaseService.create` | đưa dữ liệu đã validate sang repository (`repo.create(dict)`) |
| `model_dump(exclude_unset=True)` | chỉ lấy field client **có gửi** | `BaseService.update` | nền của PATCH: field không gửi thì không đụng tới |

### Partial update và `null`

```python
class StudentUpdate(BaseSchema):
    name: str = Field(default=None, max_length=255)  # type: ignore[assignment]
```

- **Là gì:** field có `default` thì không bắt buộc. Kiểu `str` (không phải `str | None`) thì từ chối giá trị `null`.
- **Dùng ở đâu:** `UserUpdate`, `StudentUpdate`.
- **Để làm gì:** PATCH phân biệt được ba trường hợp:

| Client gửi | Kết quả |
|---|---|
| không có `name` | giữ tên cũ (`exclude_unset` bỏ field này) |
| `"name": "Mới"` | đổi tên |
| `"name": null` | **422**. Nếu khai báo `str \| None`, `null` sẽ đi tới cột NOT NULL và DB báo lỗi 500 |

`# type: ignore` vì gán `None` cho kiểu `str` là sai theo type checker. Đây là chủ đích.

### pydantic-settings

- **Là gì:** `Settings(BaseSettings)` đọc biến môi trường và file `.env`, rồi ép kiểu theo khai báo.
- **Dùng ở đâu:** [app/core/config.py](../app/core/config.py), dùng qua `from app.core.config import settings`.
- **Để làm gì:**
  - Cấu hình có **kiểu**: `"false"` thành `bool`, `'["http://a"]'` thành `list[str]`, `TOKEN_EXPIRE_MINUTES` thành `int | None`.
  - Field không có default (`database_url`) là **bắt buộc**: thiếu thì app báo lỗi ngay khi khởi động, không đợi tới lúc có request.
  - Một chỗ duy nhất để xem app có những cấu hình gì, tương đương `config/*.php` cộng `env()`.

### Thứ tự validate và `FieldError`

- **Là gì:** Pydantic validate xong **toàn bộ** body rồi route mới chạy. Kiểm tra cần DB (trùng email) chỉ chạy được trong service, tức là *sau* bước này.
- **Dùng ở đâu:** `UserService._check_email_free` raise `FieldError("email", ...)`.
- **Để làm gì:** `FieldError` trả 422 **đúng format của Pydantic** (`loc: ["body", "email"]`), nên frontend hiển thị lỗi dưới ô email bằng cùng code xử lý lỗi validate. Hệ quả: body vừa sai định dạng vừa trùng email thì client thấy lỗi định dạng trước, sửa xong mới thấy lỗi trùng.

---

## 5. SQLAlchemy

### Declarative mapping

```python
class Base(DeclarativeBase): ...

class BaseModel(Base):
    __abstract__ = True
    id: Mapped[int] = mapped_column(primary_key=True, sort_order=-1)

class Student(SoftDeleteMixin, BaseModel):
    __tablename__ = "students"
    name: Mapped[str] = mapped_column(String(255))
```

| Thành phần | Là gì | Để làm gì |
|---|---|---|
| `DeclarativeBase` | class gốc, giữ `metadata` (danh sách mọi bảng) | Alembic và `create_all` đọc `Base.metadata` để biết có những bảng nào |
| `Mapped[int]` | kiểu Python của cột | SQLAlchemy suy ra kiểu cột và NOT NULL. `Mapped[int \| None]` là cột cho phép NULL. IDE biết `student.age` là `int` |
| `mapped_column(...)` | cấu hình chi tiết của cột | độ dài, khoá chính, default, index... |
| `__abstract__ = True` | class không tạo bảng | `BaseModel` chỉ để kế thừa cột chung, không có bảng `base_model` |
| Mixin (`SoftDeleteMixin`) | class thường chứa cột, ghép vào model qua đa kế thừa | chỉ model nào cần soft delete mới có `del_flag`. Model không có mixin thì `delete()` xoá thật |
| `sort_order=-1` | thứ tự cột trong `CREATE TABLE` | cột `id` luôn đứng đầu bảng, dù được khai báo ở class cha |

### `default`, `server_default`, `onupdate`

| | Chạy ở đâu | Dùng cho | Để làm gì |
|---|---|---|---|
| `default=get_current_user_id` | Python, lúc INSERT | `created_by`, `updated_by` | truyền **hàm** (không có `()`) nên mỗi INSERT gọi lại hàm và lấy user của request hiện tại. Viết `get_current_user_id()` thì giá trị bị chốt một lần lúc import |
| `server_default=func.now()` | DB, nằm trong DDL (`DEFAULT now()`) | `created_at`, `updated_at`, `del_flag` | INSERT bằng SQL tay hay từ hệ thống khác vẫn có giá trị |
| `onupdate=func.now()` | SQLAlchemy thêm vào mỗi UPDATE | `updated_at`, `updated_by` | tự cập nhật mà service không phải nhớ, giống `$timestamps` |

Mọi mốc thời gian dùng `func.now()` (đồng hồ của DB), kể cả `deleted_at`. Đồng hồ của server app có thể lệch so với DB, và nhiều server app thì lệch nhau. Dùng một nguồn giờ thì thứ tự `created_at` và `deleted_at` luôn đúng.

### Session: unit of work và identity map

- **Là gì:** Session là "phiên làm việc" với DB. Nó gom các thay đổi, giữ transaction, và nhớ những object đã load.
- **Dùng ở đâu:** một session cho mỗi request (`get_db`), truyền xuống service và repository.
- **Để làm gì:** từng khái niệm:

| Khái niệm | Là gì | Ảnh hưởng tới code |
|---|---|---|
| **Unit of work** | thay đổi trên object được gom lại, gửi xuống DB khi `flush` hoặc `commit` | `repo.update` chỉ `setattr` rồi `flush`, không tự viết `UPDATE` |
| **Identity map** | trong một session, mỗi id chỉ tương ứng **một** object | `db.get(Model, id)` có thể trả object từ bộ nhớ **mà không SELECT**, nên bộ lọc soft delete (gắn vào câu SELECT) không chạy. Vì vậy `repo.get()` tự kiểm tra `is_deleted` |
| **`flush`** | gửi SQL xuống DB nhưng **chưa commit** | sau `flush` đã có `id` (`TokenService.create` cần id để trả token), và truy vấn sau trong cùng transaction thấy dữ liệu mới |
| **`commit`** | kết thúc transaction, dữ liệu thành vĩnh viễn | chỉ `transaction()` lớp ngoài cùng gọi |
| **`expire_on_commit`** (mặc định bật) | sau commit, mọi thuộc tính bị đánh dấu cũ, lần đọc sau sẽ SELECT lại | `BaseService._fresh` gọi `db.refresh(obj)` **khi session còn mở**. Nếu không, response đọc `created_at` sau khi `get_db` đã đóng session sẽ báo `DetachedInstanceError`. `TokenService` lưu `token_id` và `user_id` vào biến **trước** commit |
| **Autobegin** | câu SQL đầu tiên tự mở transaction | request chỉ đọc không cần commit; `close()` tự rollback phần còn dở |

### Truy vấn kiểu 2.0

| Cú pháp | Để làm gì |
|---|---|
| `select(Model).where(...)` | tạo câu lệnh như một object, ghép thêm điều kiện được (`_filter` nhận `stmt` và trả `stmt` mới) |
| `db.scalars(stmt).all()` / `.first()` | lấy danh sách object hoặc object đầu tiên |
| `db.scalar(stmt)` | lấy một giá trị (`count`, `id`) |
| `filter_by(email=...)` | lọc nhanh theo key=value cho `find_by`, `first_by`, `count` |
| `select(func.count()).select_from(stmt.subquery())` | đếm **đúng** số dòng của câu đã lọc. Bọc lại câu lọc nên `total` luôn khớp `items`, kể cả điều kiện soft delete (đã kiểm tra bằng cách bắt SQL thật) |

### Global filter: `do_orm_execute` + `with_loader_criteria`

```python
@event.listens_for(Session, "do_orm_execute")
def _hide_soft_deleted(state):
    if state.is_select and not state.is_column_load and not state.is_relationship_load \
            and not state.execution_options.get("include_deleted", False):
        state.statement = state.statement.options(
            with_loader_criteria(SoftDeleteMixin, lambda cls: cls.del_flag == DelFlag.OFF, include_aliases=True))
```

- **Là gì:**
  - `do_orm_execute` là hook chạy trước mọi câu lệnh ORM.
  - `with_loader_criteria` gắn điều kiện vào **mọi entity** thuộc một class (ở đây là mọi model có `SoftDeleteMixin`) xuất hiện trong câu SELECT, kể cả qua join và alias.
- **Dùng ở đâu:** [app/models/base.py](../app/models/base.py).
- **Để làm gì:** không bao giờ phải nhớ viết `WHERE del_flag = 0`. Quên một chỗ là lộ dữ liệu đã xoá ra API, mà lỗi kiểu này khó phát hiện. Đây là bản Python của **global scope** trong Eloquent (`SoftDeletingScope`).
  - Bỏ qua lazy load (`is_relationship_load`), vì câu đó đã mang điều kiện từ câu gốc.
  - Cần đọc cả bản ghi đã xoá (kiểm tra, khôi phục) thì dùng `.execution_options(include_deleted=True)`, tương đương `withTrashed()`.

### Engine và connection pool

| Cấu hình | Ở đâu | Để làm gì |
|---|---|---|
| `pool_pre_ping=True` | `app/database.py` | MySQL tự đóng kết nối nhàn rỗi quá `wait_timeout` (mặc định 8 giờ). Ping trước khi dùng thì pool tự thay kết nối chết, thay vì request đầu tiên buổi sáng gặp "MySQL server has gone away" |
| `StaticPool` | `tests/test_api.py` | SQLite in-memory: mỗi kết nối mới là một **DB rỗng mới**. `StaticPool` buộc mọi thread dùng chung một kết nối, nên dữ liệu test tạo ra thì route đọc được |
| `check_same_thread=False` | test | route sync chạy ở worker thread khác thread đã tạo kết nối. Mặc định SQLite chặn việc dùng kết nối ở thread khác |
| `NullPool` | `migrations/env.py` | migration chạy một lần rồi thoát, không cần giữ kết nối trong pool |

---

## 6. Transaction và savepoint

### Transaction: commit và rollback

- **Là gì:** gom nhiều câu lệnh thành một khối "tất cả hoặc không gì cả". Lỗi ở giữa thì rollback, DB trở về như trước khi bắt đầu.
- **Dùng ở đâu:**
  - Mọi method ghi của service.
  - `seed()`: nhiều seeder chạy trong một transaction.
  - Đổi mật khẩu: cập nhật `users` và xoá `personal_access_tokens` cùng lúc.
- **Để làm gì:** dữ liệu không bao giờ ở trạng thái "nửa vời". Ví dụ đổi mật khẩu: không có transaction thì có thể xảy ra trường hợp mật khẩu đã đổi nhưng xoá token lỗi, và token cũ của kẻ gian vẫn sống.

### Savepoint

- **Là gì:** `SAVEPOINT sp1` đặt một mốc **bên trong** transaction. `ROLLBACK TO sp1` chỉ huỷ phần sau mốc đó, còn `RELEASE sp1` giữ lại. SQLAlchemy dùng savepoint qua `db.begin_nested()`.
- **Dùng ở đâu:** lớp trong của `transaction()` lồng nhau.
- **Để làm gì:** một bước con lỗi thì chỉ huỷ bước đó, bước lớn bên ngoài **tự quyết** đi tiếp hay huỷ hết. Ví dụ: import 100 dòng, bỏ qua dòng lỗi và giữ các dòng đúng.

### `transaction()` lồng nhau

```
with transaction(db):              ← depth 0: commit / rollback thật
    UserService(db).create(...)
        with transaction(db):      ← depth 1: SAVEPOINT
    StudentService(db).create(...)
        with transaction(db):      ← depth 1: SAVEPOINT
                                   ← commit 1 lần ở đây
```

- **Là gì:** hàm tự viết trong [app/database.py](../app/database.py). Độ sâu lồng nhau lưu trong `db.info["tx_depth"]`: depth 0 thì commit thật, depth > 0 thì dùng savepoint.
- **Dùng ở đâu:** `BaseService.create`, `update`, `delete`; `TokenService`; `seed()`.
- **Để làm gì:** service **không cần biết** mình được gọi từ đâu.
  - Gọi lẻ từ route: tự commit.
  - Nằm trong một nghiệp vụ lớn hơn: không commit sớm, nên nghiệp vụ lớn lỗi thì rollback được cả.

  Đây là hành vi của `DB::transaction()` lồng nhau trong Laravel. `db.info` là dict riêng của từng session, nên các request không ảnh hưởng nhau.

### Bẫy savepoint của pysqlite

- **Là gì:** driver `sqlite3` của Python (chế độ legacy) không gửi `BEGIN` trước `SAVEPOINT`. Khi đó `RELEASE` thực chất **commit** luôn dữ liệu.
- **Dùng ở đâu:** engine test có `connect_args={"autocommit": False}` (Python 3.12+).
- **Để làm gì:** savepoint trong test chạy giống MySQL. Thiếu cấu hình này, test "lớp ngoài lỗi thì rollback cả hai" fail, dù code đúng và trên MySQL chạy bình thường.

### Race condition khi kiểm tra rồi mới ghi

- **Là gì:** "kiểm tra chưa có rồi INSERT" có khoảng hở: hai request đến cùng lúc đều thấy "chưa có", rồi cả hai cùng INSERT.
- **Dùng ở đâu:** `_check_email_free`. Cột email đã bỏ unique index để user đã soft delete đăng ký lại được.
- **Để làm gì (biết để chủ động chấp nhận):** chỉ **unique constraint của DB** mới chặn tuyệt đối. Dự án chấp nhận khoảng hở này và ghi chú `ponytail:` trong code. Cách sửa khi cần là unique index trên generated column (`email` khi `del_flag = 0`, ngược lại là `NULL`).

---

## 7. Kiến trúc và design pattern

### Kiến trúc phân lớp

```
routes (HTTP)  →  services (nghiệp vụ, transaction)  →  repositories (truy vấn)  →  models (bảng)
                     ↕ schemas (DTO vào/ra)
```

- **Là gì:** mỗi lớp một trách nhiệm, và chỉ gọi lớp bên dưới.
- **Dùng ở đâu:** cấu trúc thư mục `app/`.
- **Để làm gì:**
  - Dùng lại nghiệp vụ ngoài HTTP: seeder gọi `UserService(db).create(...)` và có đủ hash mật khẩu, kiểm tra email mà không cần chạy server.
  - Biết sửa ở đâu: lỗi truy vấn sửa ở repository, quy tắc nghiệp vụ sửa ở service, format response sửa ở schema.
  - Test từng tầng riêng (`test_repository`, `test_service`, `test_api`).

  Khác Laravel: Eloquent model vừa là dữ liệu vừa tự truy vấn (Active Record). Ở đây model chỉ mô tả bảng, truy vấn nằm ở repository (Data Mapper).

### Các pattern

| Pattern | Ở đâu | Để làm gì |
|---|---|---|
| **Repository** | `BaseRepository` | gom truy vấn của một model vào một chỗ. CRUD, phân trang, soft delete viết **một lần** cho mọi model |
| **Service layer** | `BaseService` | chỗ đặt quy tắc nghiệp vụ (hash mật khẩu, kiểm tra email) và ranh giới transaction. Route mỏng, chỉ nhận và trả dữ liệu |
| **DTO** | `schemas/` | tách dữ liệu vào/ra khỏi model DB. Client gửi thừa field thì bị bỏ, response không lộ `password_hash`. Đổi cấu trúc bảng không làm đổi API |
| **Unit of Work** | Session SQLAlchemy | gom thay đổi và commit một lần, các repo trong một request dùng chung transaction |
| **Template Method** (hook) | `_before_create`, `_before_update`, `_filter` | class cha giữ khung xử lý (`create` gồm dump, hook, repo.create, commit), class con chỉ chèn phần riêng. Thêm quy tắc mà không chép lại cả hàm `create` |
| **Strategy** | `Storage` với `LocalStorage` / `S3Storage` | đổi nơi lưu file bằng `.env`, code upload không đổi một dòng |
| **Dependency Injection** | `Depends`, `provide()` | route không tự tạo session hay service. Test thay DB qua `dependency_overrides` |
| **Singleton** (qua cache) | `get_storage()` với `lru_cache` | một client S3 cho cả app, không tạo lại mỗi request |
| **Mixin** | `SoftDeleteMixin` | ghép tính năng soft delete vào model nào cần, không bắt mọi model phải có |

### Soft delete và audit column

- **Là gì:**
  - Soft delete: đánh dấu `del_flag = 1` thay vì xoá dòng.
  - Audit column: `created_by`/`at`, `updated_by`/`at`, `deleted_by`/`at` ghi lại ai làm và khi nào.
- **Dùng ở đâu:** `BaseModel`, `SoftDeleteMixin`, `BaseRepository.delete` và `restore`.
- **Để làm gì:** khôi phục được khi xoá nhầm, giữ lịch sử để tra cứu ("ai xoá học sinh này?"), và không làm vỡ dữ liệu liên quan. Đổi lại:
  - Mọi truy vấn phải lọc theo cờ (đã tự động hoá ở mục 5).
  - Unique constraint không dùng thẳng được (mục 6).

### Mass assignment

- **Là gì:** lỗi bảo mật khi truyền thẳng dữ liệu của client vào model. Client gửi thêm field (`del_flag: 1`, `is_active: true`) là ghi được vào cột không được phép.
- **Dùng ở đâu:** hai lớp chặn:
  1. Schema Pydantic là whitelist thật: chỉ field đã khai báo mới đi vào, vai trò của `$fillable`.
  2. `_check_keys` trong repository từ chối các cột hệ thống (`id`, `created_*`, `del_flag`...) bằng `ValueError`, là lớp chặn cuối cùng.
- **Để làm gì:** lỗi này đã gặp thật khi review: gửi `{"del_flag": 1}` qua `update()` là xoá được dòng. Lớp 2 bảo vệ cả khi một dev quên dùng schema.

### Phân trang ổn định (tie-break)

- **Là gì:** khi sort theo cột có giá trị trùng (nhiều học sinh cùng tuổi), DB không cam kết thứ tự giữa các dòng trùng.
- **Dùng ở đâu:** `paginate()` luôn thêm `id` làm khoá sort phụ.
- **Để làm gì:** không để trang 1 và trang 2 lặp hoặc sót dòng. Thiếu khoá phụ thì cùng một câu `LIMIT/OFFSET` có thể trả thứ tự khác nhau giữa hai lần gọi.

### Whitelist cột sort

- **Là gì:** `sort` lấy từ query string. Chỉ chấp nhận tên cột nằm trong `sortable`, giá trị khác thì dùng `id`.
- **Dùng ở đâu:** `sortable` của từng repository, kiểm tra trong `paginate()`.
- **Để làm gì:** client không sort được theo cột nhạy cảm (`sort=password_hash` là một cách dò dữ liệu theo thứ tự), và không đưa được chuỗi lạ vào `ORDER BY`.

### YAGNI và ghi chú `ponytail:`

- **Là gì:** *You Aren't Gonna Need It*, không viết trước thứ chưa có nhu cầu.
- **Dùng ở đâu:** không có refresh token, Faker, abilities hay phân quyền. Các comment `# ponytail:` trong code đánh dấu chỗ cố ý làm đơn giản.
- **Để làm gì:** ít code thì ít lỗi và dễ đọc. Mỗi ghi chú `ponytail:` nói rõ **giới hạn** và **cách nâng cấp**, để người sau biết đó là lựa chọn có chủ đích, không phải sót.

---

## 8. Xác thực

### Stateless và stateful

| | Stateless (JWT) | Stateful (opaque token, session) |
|---|---|---|
| Kiểm tra token | xác minh chữ ký, không tra DB | tra DB |
| Thu hồi ngay | **không** được, phải chờ hết hạn | được, xoá dòng là xong |
| Khi nào hợp | nhiều service cần xác minh token mà không truy cập DB auth | một app, một DB |

- **Là gì:** stateless nghĩa là server không lưu gì về token, mọi thông tin nằm trong token. Stateful nghĩa là server lưu trạng thái token trong DB.
- **Để làm gì (khi chọn):** quy luật cần nhớ là **muốn thu hồi tức thì thì không thể stateless hoàn toàn**. Để chặn được token sau logout, server phải nhớ token đó đã bị huỷ.

### JWT, refresh token, `token_version`

Đây là các phương án đã cân nhắc rồi loại. Biết để hiểu lý do chọn opaque token.

- **JWT:** `header.payload.signature`, server ký bằng secret. Khi verify phải cố định thuật toán (`algorithms=["HS256"]`), không tin trường `alg` trong token, nếu không kẻ gian có thể gửi token `alg: none`.
- **Refresh token:** JWT không thu hồi được nên phải sống ngắn (khoảng 15 phút). Refresh token (lưu DB, thu hồi được) dùng để xin access token mới. Đây là mô hình lai của OAuth2: gọi API là stateless, refresh là stateful. Logout vẫn hở tối đa 15 phút.
- **`token_version`** (`SecurityStamp` của ASP.NET): token mang số version, đổi mật khẩu thì tăng số, mọi token cũ cùng chết. Không thu hồi riêng được một thiết bị.

### Opaque token kiểu Sanctum (cách dự án dùng)

- **Là gì:** token là một chuỗi ngẫu nhiên không mang dữ liệu gì. Server tra bảng `personal_access_tokens` để biết token thuộc ai.
- **Dùng ở đâu:** [app/services/auth.py](../app/services/auth.py) (`TokenService`), [app/api/deps.py](../app/api/deps.py) (`get_auth_user`).
- **Để làm gì:** dự án **vốn đã tra DB mỗi request** để chặn user bị xoá hoặc bị khoá, nên lợi ích "không tra DB" của JWT không còn. Opaque token cho:
  - Logout và đổi mật khẩu có hiệu lực **ngay**.
  - Logout riêng từng thiết bị (mỗi thiết bị một dòng, có `device_name`).
  - Không cần refresh token, `token_version` hay secret để ký, nên không có secret nào có thể bị lộ.

### Định dạng `{id}|{random}`

- **Là gì:** token gửi cho client là `12|kq3Jx...`. DB lưu `sha256(kq3Jx...)` ở dòng có `id = 12`.
- **Để làm gì:**
  - Tìm dòng bằng **khoá chính** (`id`), nhanh, rồi mới so hash.
  - DB chỉ có hash: lộ DB thì kẻ gian cũng không có token dùng được.
  - Giống định dạng của Sanctum, dễ hiểu với team Laravel.

---

## 9. Bảo mật

| Kỹ thuật | Ở đâu | Để làm gì (chống lại gì) |
|---|---|---|
| **scrypt** + salt ngẫu nhiên | `hash_password` | lộ DB thì không dò ngược được mật khẩu. scrypt **chậm và tốn RAM có chủ đích**, nên brute force bằng GPU rất đắt. Salt làm hai người cùng mật khẩu có hash khác nhau, nên không dùng được bảng tra sẵn (rainbow table) |
| **sha256** cho token | `hash_token` | token có 256 bit ngẫu nhiên, không thể đoán, nên không cần hàm chậm. Hàm nhanh giữ cho mỗi request không tốn thêm thời gian. Mật khẩu do người đặt (dễ đoán) thì phải dùng scrypt |
| **So sánh thời gian hằng số** (`hmac.compare_digest`) | so mật khẩu và token | **timing attack**: phép `==` dừng ở byte sai đầu tiên, đo thời gian phản hồi thì đoán dần được từng byte. `compare_digest` luôn so hết chuỗi |
| **Dummy hash** | `UserService.login` | email không tồn tại vẫn chạy scrypt trên một hash giả, nên thời gian phản hồi như nhau và không dò được email nào đã đăng ký |
| **Một câu báo lỗi chung** | login: `Invalid email or password` | không cho biết sai email hay sai mật khẩu, nên không dò được danh sách tài khoản |
| **`secrets`** thay vì `random` | token, mật khẩu seed | `random` đoán trước được nếu biết trạng thái. `secrets` lấy nguồn ngẫu nhiên an toàn của hệ điều hành. `random` chỉ dùng cho dữ liệu mẫu (tên, tuổi học sinh) |
| **Không có mật khẩu hoặc secret mặc định** | `SEED_ADMIN_PASSWORD` để trống thì sinh ngẫu nhiên | mật khẩu mặc định (`password`) là cửa vào ai cũng biết, nhất là khi quên đổi trên production |
| **`WWW-Authenticate: Bearer`** trên 401 | `UnauthorizedError` | RFC 9110 yêu cầu có header này. Client và thư viện HTTP dựa vào nó để biết cần gửi kiểu xác thực nào |
| **Log injection** (bỏ CR/LF) | `one_line()` | client gửi `User-Agent` chứa `\n[ERROR] ...` sẽ giả được một dòng log, làm sai lệch điều tra |
| **Không log query string** | handler 500 | query string có thể chứa token hoặc dữ liệu cá nhân. File log thường được nhiều người đọc hơn DB |
| **Không trả traceback cho client** | handler 500 | traceback lộ đường dẫn file, phiên bản thư viện, câu SQL, đó là bản đồ cho kẻ tấn công |
| **Chống path traversal** | `clean_key`, `LocalStorage._path`, `_SAFE_NAME` trong log | key hoặc tên file như `../../etc/passwd` sẽ đọc hoặc ghi ra ngoài thư mục cho phép. Kiểm tra cả chuỗi lẫn `resolve().is_relative_to(root)` |
| **Whitelist đuôi file** + tên mới bằng uuid | `save_upload`, `new_key` | header `Content-Type` do client tự đặt, không tin được. Tên file gốc có thể chứa ký tự lạ hoặc trùng tên, nên chỉ giữ đuôi file |
| **Giới hạn kích thước** (`read(max_bytes + 1)`) | `save_upload` | đọc tối đa `max_bytes + 1` byte: đủ để biết file quá lớn mà không phải đọc hết một file 10GB vào RAM |
| **Regex id token** | `_TOKEN_ID` | token rác làm server trả 500 (mục 1) |
| **`.gitignore`** cho `.env`, `.env.*` | | secret thật (mật khẩu DB, key S3) không bị đưa lên Git. `!.env.example` giữ lại file mẫu |

---

## 10. Logging

| Khái niệm | Là gì | Dùng ở đâu | Để làm gì |
|---|---|---|---|
| **Cây logger** | logger tên `app.services.user` là con của logger `app`. Record đi ngược lên cha | `logging.getLogger(__name__)` trong mọi module; `setup_logging()` gắn handler vào `app` | gắn handler **một lần** ở logger `app`, mọi module bên dưới tự ghi vào đúng chỗ. Không phải cấu hình từng file |
| **Handler** | quyết định ghi log **vào đâu** | `DailyFolderHandler` tự viết | tách file theo ngày (`2026-12-30/`) và theo mức (`info.log`, `warning.log`, `error.log`), nên đọc lỗi không bị lẫn với log thường. Tương đương channel `daily` của Laravel |
| **Formatter** | quyết định **định dạng** dòng log | `FORMAT = "[%(asctime)s] [%(levelname)s] %(name)s: %(message)s"` | mỗi dòng có giờ, mức, module. Tìm được lỗi đến từ đâu |
| **`extra`** | gắn thêm thuộc tính vào LogRecord | `logger.info("...", extra={"log_file": "payment"})` | handler đọc `record.log_file` để ghi sang `payment-info.log`. Tách log theo nghiệp vụ, giống `Log::channel('payment')` |
| **`exc_info`** / `logger.exception()` | đính kèm traceback | handler 500 | giữ **toàn bộ** traceback, kể cả frame trong thư viện (SQLAlchemy, PyMySQL), vì nguyên nhân gốc thường nằm ở đó |
| **`handleError`** | xử lý lỗi xảy ra *khi ghi log* | `DailyFolderHandler.emit` | đầy ổ đĩa hay không có quyền ghi file log thì **không làm sập request** của user |

---

## 11. Lưu file và S3

| Khái niệm | Là gì | Để làm gì trong dự án |
|---|---|---|
| **Object storage** | S3 lưu file theo *key* (`avatars/2026/12/uuid.png`), không có thư mục thật, dấu `/` chỉ là quy ước tên | lưu file không phụ thuộc ổ đĩa server. Server chết hay thêm server mới đều không mất file |
| **API tương thích S3** | MinIO, Cloudflare R2, DigitalOcean Spaces dùng cùng API với AWS S3 | đổi nhà cung cấp chỉ bằng `S3_ENDPOINT_URL`. Dev chạy MinIO ở máy, production dùng AWS |
| **Presigned URL** | URL có chữ ký và thời hạn (`url(key, expires=3600)`) | cho phép tải file trong bucket **private** mà không công khai bucket và không lộ access key. Hết hạn thì link chết |
| **Key `folder/năm/tháng/uuid.ext`** | quy tắc đặt tên trong `new_key` | không trùng tên, không dùng tên gốc do client đặt (có thể chứa ký tự nguy hiểm), không dồn hàng triệu file vào một thư mục |
| **Lưu key vào DB, không lưu URL** | DB giữ `avatars/2026/12/x.png` | URL thay đổi theo driver, CDN hay domain, và presigned URL có hạn dùng. Có key thì lúc nào cũng tạo lại được URL đúng |
| **Local storage chỉ hợp một server** | file nằm trên ổ đĩa của server đã nhận upload | dùng khi dev hoặc khi chỉ có một server. Chạy hai server sau load balancer thì server B không thấy file do server A lưu, phải chuyển sang S3 |
| **boto3 là blocking** | mọi lời gọi S3 chờ mạng | trong hàm `async` phải bọc `run_in_threadpool`, nếu không một lần upload sẽ treo mọi request (mục 2) |
| **moto** | thư viện giả lập AWS trong bộ nhớ | test `S3Storage` mà không cần tài khoản AWS, mạng hay chi phí |

---

## 12. Migration (Alembic)

| Khái niệm | Là gì | Để làm gì |
|---|---|---|
| **Revision chain** | mỗi migration có `revision` (id) và `down_revision` (migration cha), tạo thành một chuỗi. Bảng `alembic_version` lưu revision hiện tại của DB | biết DB đang ở phiên bản nào và cần chạy thêm migration nào, như bảng `migrations` của Laravel |
| **`upgrade` / `downgrade`** | chạy tới hoặc lùi theo chuỗi | triển khai thay đổi schema, và lùi lại được khi bản mới lỗi |
| **Autogenerate** | so `Base.metadata` (model) với DB đang kết nối, sinh file migration nháp | không phải viết tay `op.create_table(...)`. **Luôn đọc lại** vì có giới hạn (dòng dưới) |
| Giới hạn: đổi tên cột | autogenerate thấy "cột cũ mất, cột mới xuất hiện" | nó sinh lệnh xoá cột rồi thêm cột, làm **mất dữ liệu**. Phải sửa tay thành `op.alter_column(..., new_column_name=...)` |
| Giới hạn: dialect | SQL sinh theo loại DB đang kết nối | migration đầu sinh trên SQLite ra `(CURRENT_TIMESTAMP)`, phải sửa tay thành `sa.func.now()` để chạy được trên MySQL |
| **Offline mode** (`--sql`) | in ra câu SQL thay vì chạy | xem trước DDL cho MySQL mà không cần kết nối DB, hoặc đưa file SQL cho DBA duyệt |
| **`alembic check`** | báo lỗi nếu model và migration lệch nhau | `test_migrations.py` dùng lệnh này: sửa model mà quên tạo migration thì CI fail |
| **`env.py` đọc `DATABASE_URL`** | migration lấy URL từ `settings`, không từ `alembic.ini` | một nguồn cấu hình duy nhất, không lưu mật khẩu DB trong file commit lên Git |
| **`DEFAULT (now())`** | *expression default* của MySQL | cần MySQL 8.0.13+ / MariaDB 10.2+. DB cũ hơn phải dùng `CURRENT_TIMESTAMP` |

---

## 13. Kiểm thử

| Kỹ thuật | Ở đâu | Để làm gì |
|---|---|---|
| **Fixture** (`@pytest.fixture`) | `client`, `make_session` | mỗi test có một DB **riêng và sạch**, test không phụ thuộc thứ tự chạy hay dữ liệu của test khác |
| **`conftest.py`** | `tests/conftest.py` | chạy trước mọi test: chuyển `LOG_DIR` và `STORAGE_LOCAL_DIR` sang thư mục tạm, để chạy test không ghi rác vào `storage/` thật |
| **`monkeypatch`** | `settings.token_expire_minutes = -1` | đổi cấu hình trong **một** test (tạo token đã hết hạn), tự trả lại giá trị cũ sau test |
| **`dependency_overrides`** | `app.dependency_overrides[get_db]` | test API trên SQLite in-memory mà không sửa code của app |
| **`TestClient`** | `test_api.py` | gọi HTTP vào app (đi qua routing, dependency, exception handler) mà không cần chạy server |
| **moto** (`mock_aws`) | `test_storage.py` | test S3 thật sự (put, get, presigned) không cần AWS |
| **Bắt SQL** (`before_cursor_execute`) | `test_repository.py` | kiểm tra **câu SQL thật** được sinh ra, vd câu đếm của `paginate` có lọc `del_flag`. Thứ này không thấy được qua kết quả trả về |
| **Subprocess** | `test_migrations.py` | chạy `alembic` trong một process sạch: test khác đã đăng ký bảng tạm (`plain_test`) vào `Base.metadata`, nên chạy chung process thì `check` báo lệch sai |
| **Mutation check** | lúc phát triển | cố ý phá code (bỏ so hash, bỏ savepoint, đổi dependency auth thành `def`) rồi xác nhận có test fail. Test không bao giờ fail thì không chứng minh được gì |
| **End-to-end** | chạy tay: uvicorn + MySQL + dữ liệu seed | bắt lỗi mà SQLite không có: cú pháp DDL của MySQL, `DEFAULT (now())`, múi giờ, hành vi savepoint |

**Vì sao vẫn dùng SQLite cho unit test:** nhanh (51 test chạy khoảng 8 giây) và không cần cài gì. Phần khác biệt so với MySQL được bù bằng end-to-end.

---

## 14. Git

| Lệnh / cấu hình | Là gì | Để làm gì |
|---|---|---|
| **`.gitignore`** | danh sách file Git bỏ qua | không commit secret (`.env`, `.env.*`), môi trường ảo (`.venv/`), file sinh tự động (`__pycache__/`), dữ liệu chạy (`storage/`). `!.env.example` giữ lại file mẫu cho người mới |
| **`git commit --amend --reset-author`** | viết lại commit cuối với tác giả hiện tại | sửa tên và email tác giả mà không đổi nội dung. Commit nhận hash mới |
| **`git push --force-with-lease`** | force push **có điều kiện**: chỉ đẩy khi remote vẫn đang ở commit mình biết | sau khi amend phải force push. `--force` sẽ đè mất commit người khác vừa push, còn `--force-with-lease` thấy remote đã đổi thì dừng lại |
| **`git config --local`** | cấu hình chỉ cho repo hiện tại | dùng tên và email riêng cho repo này, không ảnh hưởng các repo khác trên máy (cấu hình `--global`) |
