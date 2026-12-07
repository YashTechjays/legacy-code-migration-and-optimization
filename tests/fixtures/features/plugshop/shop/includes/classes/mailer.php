<?php
class mailer {
    function mailer() {
        $this->reset();
    }

    function reset() {
        $this->to = array();
    }

    function send($to) {
        db_query("insert into mail_log (recipient) values ('" . $to . "')");
    }

    function flush() {
        $this->to = array();
    }

    function __toString() {
        return 'mailer';
    }
}
