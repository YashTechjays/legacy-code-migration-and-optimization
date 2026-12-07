<?php
class card {
    function selection() {
        return array('id' => 'card');
    }

    function charge($amount) {
        db_query("update orders set status = 'paid'");
    }
}
