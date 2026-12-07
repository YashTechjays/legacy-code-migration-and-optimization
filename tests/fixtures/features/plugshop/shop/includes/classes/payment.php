<?php
class payment {
    function payment($module) {
        $this->module = $module;
        include('includes/modules/payment/' . $module . '.php');
    }

    function selection() {
        return $GLOBALS[$this->module]->selection();
    }
}
