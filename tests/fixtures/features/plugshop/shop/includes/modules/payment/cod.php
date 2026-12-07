<?php
class cod {
    function cod() {
        $this->enabled = true;
    }

    function selection() {
        return array('id' => 'cod', 'fee' => cod_fee());
    }
}

function cod_fee() {
    return 2;
}
