# Northwind database explorer

A Django site for the classic [Northwind sample database](https://github.com/pthom/northwind_psql): a
trading company with 77 products, 91 customers and 830 orders from July 1996 to May 1998. On this site
you run that company. You sell, ship, buy from suppliers and count the stock, and customers have a
portal of their own. One command brings the data to today, and from then on a simulator adds orders
and deliveries every day.

![The statistics dashboard](img/dashboard.png)

## Contents

- [What it does](#what-it-does)
- [Installation](#installation)
- [Northwind today](#northwind-today)
- [Roles](#roles)
- [Customer portal](#customer-portal)
- [Running the tests](#running-the-tests)
- [Going online](#going-online)
- [How the numbers are worked out](#how-the-numbers-are-worked-out)
- [Pages](#pages)
- [How the code is organised](#how-the-code-is-organised)
- [License](#license)

## What it does

- **Browse.** Products, suppliers, categories and shippers are open to everyone. Orders, customers
  and employees are for the people of Northwind. Every product, supplier, category, order, customer
  and employee has its own page.
- **Search.** One search box for products, suppliers, customers, employees and order numbers.
  Accents don't matter, so "cote" finds "Côte de Blaye".
- **Sell.** An order gets today's date and prices and takes its products out of stock. It prints as an
  invoice. Until it ships it can be cancelled, which puts the products back.
- **Buy.** The site works out what to buy from each supplier, from the stock and how fast a product
  sells. A purchase prints as a letter to the supplier, and its goods can come in bit by bit.
- **Follow the stock.** Each product lists everything that changed its stock, with the reason, the
  person and the units left after it. After a stock count you fill in how many there really are.
- **Customer portal.** Customers see their own orders and invoices, order again and ask for quotes.
- **Statistics.** Ten pages with sales per month, employee, customer, country, category, supplier and
  product, plus discounts, delivery times and stock. Filter by period, country and category, compare
  with the year before, and download any table as CSV.
- **Product lists.** Collect products with quantities and see what they cost together.

| | |
|---|---|
| ![The front page, with what there is to do](img/frontpage.png) | ![What a customer sees](img/portal.png) |
| ![Employee sales in 2026 next to 2025](img/report.png) | ![The stock of a product and what changed it](img/stock.png) |
| ![An order](img/order.png) | ![A product list](img/listcreation.png) |

## Installation

You need Python 3.12 or newer and PostgreSQL 15 or newer. On Windows, `createdb` and `psql` are in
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

The site is at http://127.0.0.1:8000/ and the admin at http://127.0.0.1:8000/admin/. Everything still
happens in the nineties. The next chapter changes that.

If it stops with "couldn't get a connection after 5.00 sec", the reason is a few lines above that.
Usually PostgreSQL isn't running or the password in `config.toml` is wrong.

### After an update

Stop the site first, so that `migrate` doesn't have to wait for it.

```
pip install -r requirements.txt
python manage.py migrate
```

## Northwind today

```
python manage.py bring_to_today
```

This moves all dates by 28 years, so Northwind's last order is of 6 May 2026 instead of 6 May 1998.
After 28 years every date is on the same day of the week again. A simulator then fills in the days
until today, which takes a few seconds. While the site runs it goes on by itself.

- On every weekday goods come in, orders ship and customers order something they ordered before. On
  Mondays Northwind buys what is running low.
- The simulator leaves the orders and purchases of people alone. It never orders for a customer with
  an account in the portal.
- You can pause it in the admin, under Simulation. Afterwards it catches up on the days it missed.

This command takes Northwind back to how it came:

```
python manage.py restore_northwind
```

It asks first. Then it removes the orders, purchases and quotes of people and the simulator, undoes
every change in the stock and moves the dates back. Accounts, access to the portal and product lists
stay.

## Roles

Whoever signs up gets an account for product lists, and nothing of Northwind's office. For that,
`migrate` creates four roles. Give them to people in the admin, as groups under Users. One person can
have several, and a superuser may do everything.

| Role | May |
|---|---|
| Office | see orders, customers, employees, purchases, quotes and statistics |
| Sales | place and cancel orders, answer quotes, and give customers access to the portal |
| Purchasing | buy from suppliers and cancel purchases |
| Warehouse | mark orders as shipped, receive goods and count the stock |

The last three see everything Office sees. You can change what a role may do in the admin, under
Groups.

People can only ship and cancel orders that were placed on this site. Northwind's own orders stay as
they are, apart from the 21 that were still open in 1998. The simulator ships those.

## Customer portal

1. Someone from Sales opens a customer, chooses Portal access and makes a link.
2. They send it to the customer. This site sends no mail.
3. Whoever opens the link first signs in or makes an account, and from then on sees the orders of that
   customer. The link works once, and for seven days.

A customer sees their own orders with the invoices, and nobody else's. They can order the same again,
cancel an order they placed until it ships, and ask for a quote. Sales answers with a discount for each
product, the freight and a date until which the offer is valid. When the customer accepts, it becomes
an order at these prices.

## Running the tests

This run needs no PostgreSQL. It uses SQLite tables made from the models:

```
python manage.py test --settings=northwind.test_settings
```

This one uses the real table definitions, so it also notices a model that doesn't fit the database.
It creates a database called `test_northwind` and removes it again. Your own data stays untouched.

```
python manage.py test --settings=northwind.postgres_test_settings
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

The simulator runs inside the server. With several processes they take turns, so no day happens twice.

A new secret key signs everyone out, and links to the portal that nobody has used yet stop working.

## How the numbers are worked out

- **Amounts.** Every order line is rounded to whole cents after its discount, as on an invoice.
  Freight is not part of the revenue.
- **Year before.** A chosen period is compared with the same days one year earlier. Days after
  Northwind's last order don't count, so 1998 is compared with 1 January to 6 May 1997. When you place
  an order today, the years without any orders in between are left out, so the comparison for 1998
  stays the same.
- **Late.** An order is late when it ships after the date the customer asked for.
- **What to buy.** A product runs low when the units in stock and on order together are at or below its
  reorder level, or will be sold within 30 days at the speed of the last 90 days. The suggested
  quantity, in whole tens, brings them to what sells in 60 days, and to twice the reorder level or
  more.
- **Freight.** Northwind has no prices for shipping. An order in the portal and an offer start from what
  the shipper charged per unit on average.
- **Purchases.** Northwind doesn't say what it pays its suppliers, so purchases have units but no
  amounts.

## Pages

Office stands for all four roles here, because each of them sees these pages.

| Address | Page | Who |
|---|---|---|
| `/` | Front page | everyone, customers go on to the portal |
| `/search/` | Search | everyone, Office finds more |
| `/products/`, `/products/<id>/` | Products | everyone, Office sees sales and stock too |
| `/suppliers/`, `/suppliers/<id>/` | Suppliers | everyone, Office sees sales and purchases too |
| `/categories/`, `/categories/<id>/` | Categories | everyone |
| `/shippers/` | Shippers | everyone |
| `/orders/`, `/orders/<id>/` | Orders | Office |
| `/orders/new/` | New order | Sales |
| `/quotes/`, `/quotes/<id>/` | Quotes that customers asked for | Office, Sales answers |
| `/purchases/`, `/purchases/<id>/` | Purchases | Office, Warehouse receives, Purchasing cancels |
| `/purchases/what-to-buy/` | What is running low, by supplier | Office |
| `/purchases/new/<supplier id>/` | New purchase | Purchasing |
| `/products/<id>/stock/` | The stock of a product and what changed it | Office, Warehouse counts |
| `/customers/`, `/customers/<id>/` | Customers | Office |
| `/customers/<id>/portal/` | Who sees the portal of a customer | Sales |
| `/demographics/` | Customer types | Office |
| `/employees/`, `/employees/<id>/` | Employees | Office |
| `/organisation/` | Organisation chart and territories | Office |
| `/statistics/` | Dashboard | Office |
| `/statistics/monthly-sales/` | Monthly sales | Office |
| `/statistics/sales-by-category/` | Sales by category | Office |
| `/statistics/sales-by-country/` | Sales by country | Office |
| `/statistics/employee-sales/` | Employee sales | Office |
| `/statistics/vendor-revenue/` | Vendor revenue | Office |
| `/statistics/top-products/` | The 20 best selling products | Office |
| `/statistics/avg-order-value/` | Average order per customer | Office |
| `/statistics/discounts/` | Discounts and what they cost | Office |
| `/statistics/delivery-times/` | Delivery times, late orders and freight | Office |
| `/statistics/inventory/` | Stock and what to buy | Office |
| `/portal/` | The portal of a customer | customers |
| `/portal/orders/`, `/portal/orders/<id>/` | Their orders and invoices | customers |
| `/portal/orders/new/` | New order | customers |
| `/portal/quotes/`, `/portal/quotes/<id>/` | Their quotes | customers |
| `/portal/quotes/new/` | Ask for a quote | customers |
| `/account/product-lists/` | Your product lists | everyone with an account |
| `/password-change/` | Your password | everyone with an account |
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
main/                         Products, orders, customers, employees and statistics
  models.py                   14 Northwind tables and 4 of the site's own
  services/                   Every query and calculation, one module per subject
  views/                      Reads the request, asks a service, picks a template
  views/reports.py            One short class per statistics page
  tables.py, charts.py        Tables (also as CSV) and charts of the statistics pages
  forms.py                    New order, statistics filter, sign up and sign in
  roles.py                    The four roles and what they may do
  sign_in_limit.py            The limit on wrong passwords
  static/                     Styles, scripts and the libraries, no CDN
  templates/
  tests/
stock/                        Purchases, the stock ledger and what to buy
portal/                       The pages of customers, their access and quotes
simulation/                   Moving the dates, the simulator and the way back
account/                      Product lists
```

- **Models.** The Northwind tables exist already, so Django leaves them alone (`managed = False`). It
  only creates the tables that this site adds.
- **Stock.** Only `move` in `stock/services/ledger.py` changes the units in stock, and it writes down
  every change. To sell, receive or count, call the services in `main` and `stock` that use it.
- **Who may do what.** Every page of the office has `@only_for(...)` from `main/roles.py`, and every page
  of the portal `@customer_only`, which hands the view its customer. A query for a customer starts from
  that customer, so somebody else's order is a 404.
- **The simulator** starts at the end of `northwind/wsgi.py` and `asgi.py`, so only a server runs it.
  Commands and tests don't.
- **Two-column keys.** `order_details`, `employee_territories` and `customer_customer_demo` have a
  primary key of two columns. Their models use Django's `CompositePrimaryKey`, which the admin can't
  edit yet. The admin shows the lines of an order as text.
- **A new statistics page** needs a function in `services/sales.py` that returns rows, a class in
  `views/reports.py` that names its columns and chart, an address in `urls.py` and a link in the menu
  in `base.html`. Filters, the comparison with the year before, the chart and CSV come with the class.

Built with Django 6.1, psycopg 3, Bootstrap 5.3, DataTables 2.3, Chart.js 4.6 and jQuery 3.7.

## License

Public domain
