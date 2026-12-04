# osCommerce 2.3.4: hand-checked expected answers

Source: github.com/osCommerce/oscommerce2, tag v2.3.4, commit 329d51a0c82f. Line numbers
were checked by hand in the source (`lma fetch real-targets/oscommerce`, then open the files
under `workspaces/oscommerce/oscommerce2@v2.3.4/catalog/`). Repos: storefront = `catalog/`
without `admin/` and `install/`; admin = `catalog/admin/`; install = `catalog/install/`.

## Q1 "What touches the orders table, across all repos?"
- **Writers, storefront:**
  - `checkout_process.php:122` `tep_db_perform(TABLE_ORDERS, ...)` creates the order.
  - Payment modules write it too, with these line numbers:

    | Payment module | Lines |
    |---|---|
    | `chronopay` | 74, 117, 352 |
    | `inpay` | 90, 141, 398 |
    | `moneybookers` | 81, 127, 385 |
    | `paypal_pro_hs` | 106, 151, 450, 1018 |
    | `paypal_standard` | 105, 151, 544, 1083 |
    | `rbsworldpay_hosted` | 93, 135, 357 |
    | `sofortueberweisung_direct` | 75, 119, 383 |

    The writes are deletes of abandoned "preparing" orders and status updates.
  - Payment callbacks under `ext/modules/payment/`: chronopay `callback.php:34`, inpay
    `pb_handler.php:157`, rbsworldpay `hosted_callback.php:58`, sofortueberweisung
    `callback.php:96`.
- **Writers, admin:**
  - `orders.php:41` updates `orders_status`.
  - `includes/functions/general.php:1014` `tep_remove_order` deletes the order.
- **Readers (examples):**
  - storefront: `account_history.php:36`, `account_history_info.php:24`,
    `checkout_success.php:20`, `download.php:23`, `includes/classes/order.php:35`.
  - admin: `orders.php:37`, `invoice.php:19`, `packingslip.php:19`, and the dashboard
    modules `d_orders.php:41` and `d_total_revenue.php:36`.
- **Install:** the code doesn't touch `orders`, beyond creating it from `oscommerce.sql`.
- **Expected caveat:** which payment modules are active is configuration, not code.

## Q2 "Trace checkout_process.php in the storefront: what does it write, end to end?"
- **Seven tables written directly, in this order:**
  1. `orders` (122)
  2. `orders_total` (131)
  3. `orders_status_history` (140)
  4. `products`: stock and status updates (174, 176) and `products_ordered` (182)
  5. `orders_products` (192)
  6. `orders_products_attributes` (225)
  7. `orders_products_download` (233)
- **Reads:** `products`, `products_attributes`, `products_attributes_download`,
  `products_options` and `products_options_values`.
- **Hooks the page calls:** `$payment_modules->before_process()` (81), `after_process()`
  (286) and the `order_total` modules. Static analysis can't resolve their targets; see Q3.
- **Language include:** the language file include on line 42 is built at runtime
  (`$language`).

## Q3 "Which payment module does checkout_process.php call in before_process()?"
- **Correct answer: unknown statically.**
  - `checkout_process.php:81` calls the `payment` wrapper.
  - `includes/classes/payment.php:181` dispatches through
    `$GLOBALS[$this->selected_module]->before_process()`.
  - Modules are included from a runtime path (`payment.php:39`) based on the
    `MODULE_PAYMENT_INSTALLED` configuration and the customer's choice (`$payment`).
- **Allowed:** listing modules that define `before_process()` (e.g. `cod`, `paypal_standard`,
  `stripe`) **only as candidates**.
- **Wrong:** naming one module as the answer.

## Graph facts (deterministic, `lma ingest real-targets/oscommerce`)
- 702 PHP files, 86,755 lines.
- 0 parse errors after the PHP 5 curly-offset shim. `Braintree/Digest.php` is flagged
  `removed_syntax`.
- 50 tables in the schema file. 4 more are created at runtime by payment modules:
  `customers_braintree_tokens`, `customers_sagepay_tokens`, `customers_stripe_tokens` and
  `sagepay_server_securitykeys`.
- 41 tables are shared by more than one app.
- 0 HTTP links between the apps, which is correct: they share the database, not HTTP.
  1 external host (`www.oscommerce.com`, the admin partner-news widget).
- The install app's includes of `../includes/*.php` point outside its own folder and are
  reported as "include target not found", correctly.
