<?php
// Negative control for `lma rector`: PHP 5 constructs that must be reported.
class Cart
{
    var $items;

    function Cart()
    {
        $this->items = array();
    }

    function total($prices)
    {
        $sum = 0;
        reset($prices);
        while (list($id, $price) = each($prices)) {
            $sum += $price;
        }
        return $sum;
    }
}

function code_ok($code)
{
    return ereg('^[A-Z]+$', $code);
}

$by_len = create_function('$a, $b', 'return strlen($a) - strlen($b);');
