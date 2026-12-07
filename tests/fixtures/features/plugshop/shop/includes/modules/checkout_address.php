<?php
// address form shared by the two checkout pages
function checkout_address_form($type) {
    return '<form>' . $type . '</form>';
}
echo checkout_address_form($address_type);
