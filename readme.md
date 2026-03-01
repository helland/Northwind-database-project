# Northwind Database Explorer

A Django web application for exploring and analyzing the classic [Northwind database](https://github.com/pthom/northwind_psql). Features interactive DataTables, user authentication, custom product lists, and 8 statistics/analytics pages.

## Table of Contents

- [Features](#features)
- [Tech Stack](#tech-stack)
- [Installation](#installation)
- [Running Tests](#running-tests)
- [Project Structure](#project-structure)
- [Pages & Routes](#pages--routes)
- [Architecture](#architecture)
- [License](#license)

## Features

- **Interactive DataTables** — all data views use [DataTables](https://datatables.net/) with search, sort, and pagination
- **Bootstrap 5 UI** — responsive navbar, cards, badges, and mobile-friendly layout
- **User Authentication** — registration, login/logout with crispy forms
- **Data Browsing** — products, suppliers, categories, shippers, customers, employees, orders, demographics
- **Custom Product Lists** — authenticated users can build, save, and review product collections
- **8 Statistics Pages** (login required):
  - Employee sales performance
  - Sales by category
  - Vendor/supplier revenue
  - Monthly sales trends
  - Average order value per customer
  - Delivery times per shipper
  - Top-selling products
  - Inventory summary with reorder status
- **Service Layer** — all complex ORM queries encapsulated in `services.py`
- **TOML Configuration** — secrets and database credentials in `config.toml` (not committed)
- **110 Automated Tests** — models, forms, URLs, views, services, analytics

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Framework | Django 6.0 |
| Database | PostgreSQL (Northwind) + SQLite (tests) |
| Frontend | Bootstrap 5.3, jQuery 3.7, DataTables 2.0, Bootstrap Icons |
| Forms | django-crispy-forms + crispy-bootstrap5 |
| Config | TOML |
| Static assets | Served locally (no CDN dependencies) |

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/helland/Northwind-database-project.git
cd Northwind-database-project
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set up PostgreSQL

Ensure PostgreSQL is running, then create and populate the Northwind database:

```bash
createdb northwind
psql northwind < northwind.sql   # from https://github.com/pthom/northwind_psql
```

### 5. Configure `config.toml`

Create `config.toml` in the project root:

```toml
[django]
secret_key = "your-secret-key-here"
debug = true
allowed_hosts = ["localhost", "127.0.0.1"]

[database]
engine = "django.db.backends.postgresql"
name = "northwind"
user = "postgres"
password = "your-password"
host = "localhost"
port = "5432"
```

### 6. Run migrations

```bash
python manage.py migrate
```

### 7. Create a superuser (optional)

```bash
python manage.py createsuperuser
```

### 8. Start the development server

```bash
python manage.py runserver
```

Open http://127.0.0.1:8000/ in your browser.

## Running Tests

Tests use an in-memory SQLite database, so PostgreSQL is **not** required:

```bash
python manage.py test main account --settings=northwind.test_settings -v2
```

## Project Structure

```
Northwind-database-project/
├── config.toml                  # Database & secret config (not committed)
├── manage.py
├── requirements.txt
├── northwind/                   # Project settings & root URL config
│   ├── settings.py
│   ├── test_settings.py         # SQLite test overrides
│   ├── test_runner.py           # Forces managed=True for test DB
│   ├── urls.py
│   └── wsgi.py
├── main/                        # Primary application
│   ├── models.py                # 16 models (12 unmanaged Northwind + 2 managed)
│   ├── services.py              # Service layer (all ORM queries)
│   ├── views.py                 # Thin views delegating to services
│   ├── forms.py                 # Register, Login, ProductSelection forms
│   ├── admin.py                 # Admin registration for all models
│   ├── urls.py                  # All routes
│   ├── tests.py                 # 100+ tests
│   ├── static/
│   │   ├── style.css
│   │   └── libs/                # Local Bootstrap, jQuery, DataTables, Icons
│   └── templates/
│       ├── main/                # Data views, home, product selection
│       │   └── statistics/      # 9 statistics templates
│       └── registration/        # Login, sign-up
├── account/                     # User product list management
│   ├── views.py
│   ├── urls.py
│   ├── tests.py
│   └── templates/account/       # Product list views
└── productionfiles/             # collectstatic output
```

## Pages & Routes

### Public (no login required)

| URL | Page |
|-----|------|
| `/` | Home / dashboard |
| `/products/` | All products with supplier & category |
| `/suppliers/` | Supplier directory |
| `/categories/` | Product categories |
| `/shippers/` | Shipping companies |
| `/login/` | Login |
| `/sign-up/` | Registration |

### Authenticated

| URL | Page |
|-----|------|
| `/orders/` | Order details with line items |
| `/customers/` | Customer directory |
| `/employees/` | Employee listing |
| `/demographics/` | Customer demographics |
| `/create-product-list/` | Build a product collection |
| `/save-product-list/` | Save the current list |
| `/account/product-lists/` | My saved lists |
| `/account/product-lists/list-details/<id>/` | List detail view |

### Statistics (authenticated)

| URL | Page |
|-----|------|
| `/statistics/` | Analytics dashboard |
| `/statistics/employee-sales/` | Revenue per employee |
| `/statistics/sales-by-category/` | Revenue per category |
| `/statistics/vendor-revenue/` | Revenue per supplier |
| `/statistics/monthly-sales/` | Monthly sales trends |
| `/statistics/avg-order-value/` | Avg order value per customer |
| `/statistics/delivery-times/` | Avg delivery time per shipper |
| `/statistics/top-products/` | Top 20 products by revenue |
| `/statistics/inventory/` | Inventory & reorder status |

## Architecture

```
Request → URL router → View (thin) → Service layer → ORM → PostgreSQL
                         ↓
                      Template (Bootstrap 5 + DataTables)
```

- **Models** map to the pre-existing Northwind PostgreSQL tables (`managed = False`). Only `ProductList` and `ProductListEntry` are Django-managed.
- **Services** (`services.py`) encapsulate all complex queries — aggregations, joins, annotations — keeping views thin.
- **Templates** use a shared `base.html` with Bootstrap 5 navbar, local static assets, and automatic DataTables initialization on any table with the `.datatable` CSS class.

## License

Public domain
