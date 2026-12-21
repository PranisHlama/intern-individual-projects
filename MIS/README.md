# MIS Builder for Odoo 20

MIS Builder (OCA) running on Odoo 20, with four extension modules: automatic variance, a standalone menu, Change Analysis and Target Alerts.

Every module needed is in the `addons` folder, so only one folder has to be added to the Odoo addons path.

## Modules

| Module | What it does | Source |
|---|---|---|
| `mis_builder` | Build management reports (KPIs, periods, comparisons) from any Odoo data | OCA, with two Odoo 20 fixes (see below) |
| `report_xlsx` | Excel export, needed by MIS Builder | OCA |
| `date_range` | Date ranges for report periods, needed by MIS Builder | OCA |
| `mis_builder_variance` | In comparison mode, adds a column with the difference between two periods, in amount and % | Custom |
| `mis_builder_standalone_menu` | Opens MIS Builder as its own app in the main menu, instead of under Accounting | Custom |
| `mis_builder_change_analysis` | Explains a change in a KPI: which vendors, products and orders caused the difference | Custom |
| `mis_builder_kpi_watch` (Target Alerts) | Set a target for a KPI; when it is off track, a to-do is created for the responsible user, explained by Change Analysis | Custom |

Dependencies between them:

```
mis_builder_kpi_watch
├── mis_builder_change_analysis ── mis_builder_variance ── mis_builder
│                                  (also purchase, stock)    ├── report_xlsx
└── mis_builder_standalone_menu ── mis_builder               ├── date_range
                                                             └── account, board
```

## Requirements

- Odoo 20.0 (Community is enough)
- The Python packages `xlsxwriter` and `xlrd` (for the Excel export). The official Odoo 20 Docker image already has them; otherwise run `pip install xlsxwriter xlrd`.
- The Odoo apps Accounting/Invoicing, Purchase and Inventory are installed automatically as dependencies.

## Install

1. Clone this repository and switch to the `MIS` branch. Everything is in the `MIS` folder:

   ```bash
   git clone https://github.com/PranisHlama/intern-individual-projects.git
   cd intern-individual-projects
   git switch MIS
   ```

2. Add the `MIS/addons` folder to the `addons_path` in your Odoo configuration file, after the standard Odoo addons. For example:

   ```ini
   addons_path = /usr/lib/python3/dist-packages/odoo/addons,/path/to/intern-individual-projects/MIS/addons
   ```

3. Restart Odoo.

4. In Odoo, turn on the developer mode, go to **Apps** and click **Update Apps List**.

5. In the search bar, remove the **Apps** filter (it hides modules that are not full apps). Then search for **MIS Builder Target Alerts** and click **Activate**. This installs all seven modules at once. To install only some of them, activate them one by one, starting with `mis_builder`.

   From the command line, the same is:

   ```bash
   odoo -c <your config file> -d <your database> -i mis_builder_kpi_watch --stop-after-init
   ```

6. Open the new **MIS Reporting** app from the main menu. Its menus are visible to users with Accounting rights (the admin user has them).

## Demo data (optional)

The `MIS/scripts` folder fills a database with sample purchase data and ready-made reports, so the dashboards are not empty. The data is for a sample café; names and amounts are made up.

Use a test database, not a real one. The company currency must be USD (the default for a new database). Run the scripts in this order with the Odoo shell:

```bash
odoo shell -c <your config file> -d <your database> < MIS/scripts/1_mis_dashboard.py
odoo shell -c <your config file> -d <your database> < MIS/scripts/2_oct_nov_2026.py
odoo shell -c <your config file> -d <your database> < MIS/scripts/3_styles_and_category_template.py
odoo shell -c <your config file> -d <your database> < MIS/scripts/4_explain_demo.py
```

| Script | What it adds |
|---|---|
| `1_mis_dashboard.py` | The report template "Monthly Purchase Spend" (purchase spend, stock value, order count, average order), a monthly dashboard, and purchase orders and stock for August and September 2026 |
| `2_oct_nov_2026.py` | Purchase orders for October and November 2026, two more report instances and KPI targets |
| `3_styles_and_category_template.py` | Report styles, the template "Purchase Breakdown by Category" and one example report |
| `4_explain_demo.py` | Vendors, products and orders that show how Change Analysis explains a change |

The scripts can be run again: they look up existing records by name first.

## Changes to the OCA code

`addons/mis_builder` is OCA `mis_builder` from the Odoo 20 migration pull request, with two fixes already applied. The `patches` folder shows exactly what was changed:

| Patch | Why |
|---|---|
| `001-odoo20-read-group.patch` | Odoo 20 changed how grouped sums are read. Sums of stored fields now use the new aggregate format, and the record count (`__count`) is kept when pro-rata amounts are parsed. |
| `002-query-domain-helper.patch` | Moves the building of the query domain and date range into its own method, `_get_query_domain`, so Change Analysis can reuse it. The behaviour is unchanged. |

Upstream versions used:

| Module | Repository | Pull request | Commit |
|---|---|---|---|
| `mis_builder` | https://github.com/OCA/mis-builder | 842 | `1eed00567b57c025aa82840220a96b454a0d6d56` |
| `report_xlsx` | https://github.com/OCA/reporting-engine | 1203 | `b07289ada619afe1c36cef8df47cfb31794aa3af` |
| `date_range` | https://github.com/OCA/server-ux | 1341 | `57e5e24cfa7d2e13706417491eb71ad249e2e67f` |

## Tests

The custom modules have their own tests. To run them on a test database:

```bash
odoo -c <your config file> -d <test database> -i mis_builder_kpi_watch --test-tags /mis_builder_change_analysis,/mis_builder_kpi_watch --stop-after-init
```

## Licence

All modules are licensed under the GNU Affero General Public License v3 (AGPL-3), like the OCA modules they build on. See `LICENSE`.
