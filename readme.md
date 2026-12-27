# Northwind database explorer

A Django site for the classic [Northwind sample database](https://github.com/pthom/northwind_psql): a
trading company with 77 products, 91 customers and 830 orders from July 1996 to May 1998. You can
browse the data, place new orders and compare sales in ten statistics pages.

![The statistics dashboard](img/dashboard.png)

## Contents

- [What it does](#what-it-does)
- [Installation](#installation)
- [Roles](#roles)
- [Running the tests](#running-the-tests)
- [Going online](#going-online)
- [How the numbers are worked out](#how-the-numbers-are-worked-out)
- [Pages](#pages)
- [How the code is organised](#how-the-code-is-organised)
- [License](#license)

## What it does

- **Browse.** Products, suppliers, categories and shippers are open to everyone. Orders, customers
  and employees need an account. Every product, supplier, category, order, customer and employee has
  its own page, and an order prints as an invoice.
- **Search.** One search box for products, suppliers, customers, employees and order numbers.
  Accents don't matter, so "cote" finds "Côte de Blaye".
- **Place orders.** An order gets today's date and prices and takes its products out of stock. Until
  it ships it can be cancelled, which puts them back.
- **Statistics.** Sales per month, employee, customer, country, category, supplier and product, plus
  discounts, delivery times and stock. Filter by period, country and category, compare with the year
  before, and download any table as CSV.
- **Product lists.** Collect products with quantities and see what they cost together.

| | |
|---|---|
| ![Employee sales in 1998 next to 1997](img/report.png) | ![An order](img/order.png) |
| ![The front page](img/frontpage.png) | ![A product list](img/listcreation.png) |

## Installation

You need Python 3.12 or newer and PostgreSQL. On Windows, `createdb` and `psql` are in
`C:\Program Files\PostgreSQL\<version>\bin`.

### 1. Get the code and its packages

```
git clone https://github.com/helland/Northwind-database-project.git
cd Northwind-database-project
python -m venv .venv
```

Activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell or
`source .venv/bin/activate` on macOS and Linux. Then:

```
pip install -r requirements.txt
```

### 2. Create the database

Download `northwind.sql` from [northwind_psql](https://github.com/pthom/northwind_psql).

```
createdb -U postgres northwind
psql -U postgres -d northwind -f northwind.sql
```

### 3. Fill in your settings

```
cp config.example.toml config.toml
```

Put your database password and a secret key of your own in `config.toml`. The file tells how to make
a key. Git ignores it, so it stays on your computer.

### 4. Start the site

```
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The site is at http://127.0.0.1:8000/ and the admin at http://127.0.0.1:8000/admin/.

If it stops with "couldn't get a connection after 5.00 sec", the reason is a few lines above that.
Usually PostgreSQL isn't running or the password in `config.toml` is wrong.

### After an update

```
pip install -r requirements.txt
python manage.py migrate
```

## Roles

Everyone with an account can look at orders. `migrate` creates two groups for those who may do more.
Give them to people in the admin, under Users. A superuser may do everything.

| Group | May |
|---|---|
| Sales | place and cancel orders |
| Warehouse | mark orders as shipped |

The site only ships and cancels orders that were placed on it. Northwind's own orders stay as they
are, also the 21 that never shipped. To get back to Northwind's own data, remove everything that was
placed on the site and put the products back in stock:

```
python manage.py remove_placed_orders
```

## Running the tests

This run needs no PostgreSQL. It uses SQLite tables made from the models:

```
python manage.py test main account --settings=northwind.test_settings
```

This one uses the real table definitions, so it also notices a model that doesn't fit the database.
It creates a database called `test_northwind` and removes it again. Your own data stays untouched.

```
python manage.py test main account --settings=northwind.postgres_test_settings
```

It connects as `postgres` with the password in the `PGPASSWORD` environment variable. `PGHOST`,
`PGPORT` and `PGUSER` work too. GitHub does both runs for every push.

## Going online

1. In `config.toml`, set `debug = false`, put your domain in `allowed_hosts` and use a new secret key.
2. Run `python manage.py migrate` and `python manage.py collectstatic`, also after every update.
3. Don't use `runserver`. Start the site with a real web server such as
   [Waitress](https://docs.pylonsproject.org/projects/waitress/), which runs on Windows and Linux:

   ```
   pip install waitress
   waitress-serve --listen=127.0.0.1:8000 --trusted-proxy=127.0.0.1 --trusted-proxy-headers="x-forwarded-for x-forwarded-proto" northwind.wsgi:application
   ```

4. Put a server with an https certificate in front of it, for example Caddy or nginx, that sets the
   headers `X-Forwarded-For` and `X-Forwarded-Proto`. Then set `behind_proxy = true` under `[https]`
   in `config.toml`.

With `debug = false` the site sends everyone to https and keeps its cookies off plain http.
[WhiteNoise](https://whitenoise.readthedocs.io/) serves the style sheets and scripts.

After five wrong passwords for one name from one address, that combination has to wait five minutes.
Each server process counts for itself.

## How the numbers are worked out

- **Amounts.** Every order line is rounded to whole cents after its discount, as on an invoice.
  Freight is not part of the revenue.
- **Year before.** A chosen period is compared with the same days one year earlier. Days after
  Northwind's last order don't count, so 1998 is compared with 1 January to 6 May 1997. When you place
  an order today, the years without any orders in between are left out, so the comparison for 1998
  stays the same.
- **Late.** An order is late when it ships after the date the customer asked for.
- **Reorder.** A product needs reordering when stock and units on order together are at or below its
  reorder level. The suggested quantity brings them to twice that level.

## Pages

| Address | Page | Who |
|---|---|---|
| `/` | Front page | everyone |
| `/search/` | Search | everyone, members find more |
| `/products/`, `/products/<id>/` | Products | everyone, members see sales too |
| `/suppliers/`, `/suppliers/<id>/` | Suppliers | everyone, members see sales too |
| `/categories/`, `/categories/<id>/` | Categories | everyone |
| `/shippers/` | Shippers | everyone |
| `/orders/`, `/orders/<id>/` | Orders | members |
| `/orders/new/` | New order | Sales |
| `/customers/`, `/customers/<id>/` | Customers | members |
| `/demographics/` | Customer types | members |
| `/employees/`, `/employees/<id>/` | Employees | members |
| `/organisation/` | Organisation chart and territories | members |
| `/statistics/` | Dashboard | members |
| `/statistics/monthly-sales/` | Monthly sales | members |
| `/statistics/sales-by-category/` | Sales by category | members |
| `/statistics/sales-by-country/` | Sales by country | members |
| `/statistics/employee-sales/` | Employee sales | members |
| `/statistics/vendor-revenue/` | Vendor revenue | members |
| `/statistics/top-products/` | The 20 best selling products | members |
| `/statistics/avg-order-value/` | Average order per customer | members |
| `/statistics/discounts/` | Discounts and what they cost | members |
| `/statistics/delivery-times/` | Delivery times, late orders and freight | members |
| `/statistics/inventory/` | Stock and what to buy | members |
| `/account/product-lists/` | Your product lists | members |
| `/password-change/` | Your password | members |
| `/sign-up/`, `/login/` | Your account | everyone |

Any statistics page also gives its table as a file with `?format=csv`.

## How the code is organised

```
Request -> urls.py -> view -> service -> Django ORM -> PostgreSQL
                        |
                        -> template (Bootstrap, DataTables, Chart.js)
```

```
northwind/                    Settings, main addresses and the test setup
  northwind_tables.sql        The real table definitions, for the PostgreSQL test run
main/                         The site
  models.py                   14 Northwind tables and 3 of the site's own
  services/                   Every query and calculation, one module per subject
  views/                      Reads the request, asks a service, picks a template
  views/reports.py            One short class per statistics page
  tables.py, charts.py        Tables (also as CSV) and charts of the statistics pages
  forms.py                    New order, statistics filter, sign up and sign in
  roles.py                    The groups Sales and Warehouse
  sign_in_limit.py            The limit on wrong passwords
  static/                     Styles, scripts and the libraries, no CDN
  templates/
  tests/
account/                      Product lists
```

- **Models.** The Northwind tables exist already, so Django leaves them alone (`managed = False`). It
  only creates `ProductList`, `ProductListEntry` and `PlacedOrder`.
- **Two-column keys.** `order_details`, `employee_territories` and `customer_customer_demo` have a
  primary key of two columns. Their models use Django's `CompositePrimaryKey`, which the admin can't
  edit yet. The admin shows the lines of an order as text.
- **A new statistics page** needs a function in `services/sales.py` that returns rows, a class in
  `views/reports.py` that names its columns and chart, an address in `urls.py` and a link in the menu
  in `base.html`. Filters, the comparison with the year before, the chart and CSV come with the class.

Built with Django 6.1, psycopg 3, Bootstrap 5.3, DataTables 2.3, Chart.js 4.6 and jQuery 3.7.

## License

Public domain
