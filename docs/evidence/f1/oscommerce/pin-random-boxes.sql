-- LMA data fixture for the F1 recording of osCommerce storefront pages (sandbox only).
-- Without it the legacy page is not deterministic: the What's New, Specials and Reviews
-- boxes pick a random row among the newest 10 (tep_random_select), so two identical
-- visits differ and `lma frontend` gates the page. A store owner can set the same values
-- in the admin panel; with 1 the pick has a single candidate.
UPDATE configuration SET configuration_value = '1'
 WHERE configuration_key IN ('MAX_RANDOM_SELECT_NEW', 'MAX_RANDOM_SELECT_SPECIALS',
                             'MAX_RANDOM_SELECT_REVIEWS');
