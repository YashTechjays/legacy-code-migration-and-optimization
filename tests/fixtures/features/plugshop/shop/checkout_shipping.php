<?php
require('includes/application_top.php');
require('includes/classes/payment.php');
$payment_modules = new payment($_GET['module']);
$choices = $payment_modules->selection();
$address_type = 'shipping';
require('includes/modules/checkout_address.php');
