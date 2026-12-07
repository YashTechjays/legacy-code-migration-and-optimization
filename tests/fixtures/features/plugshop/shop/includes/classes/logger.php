<?php
class logger {
    function logger() {
        $this->lines = array();
    }

    function flush() {
        $this->lines = array();
    }
}
