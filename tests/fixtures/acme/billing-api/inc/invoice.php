<?php
class Invoices
{
    public static function create($order_id, $amount)
    {
        $db = billing_db();
        $stmt = $db->prepare('SELECT user_id FROM orders WHERE id = ?');
        $stmt->execute(array($order_id));
        $order = $stmt->fetch();
        $ins = $db->prepare("INSERT INTO invoices (order_id, user_id, amount, due_date, status) VALUES (?, ?, ?, ?, 'open')");
        $ins->execute(array($order_id, $order['user_id'], $amount, self::dueDate()));
        return $db->lastInsertId();
    }

    public static function find($id)
    {
        $stmt = billing_db()->prepare('SELECT * FROM invoices WHERE id = ?');
        $stmt->execute(array($id));
        return $stmt->fetch();
    }

    public static function markReminded($id)
    {
        $stmt = billing_db()->prepare('UPDATE invoices SET reminded_at = NOW() WHERE id = ?');
        $stmt->execute(array($id));
    }

    private static function dueDate()
    {
        return date('Y-m-d', strtotime('+30 days'));
    }
}

function create_invoice($order_id, $amount)
{
    return Invoices::create($order_id, $amount);
}

function get_invoice($id)
{
    return Invoices::find($id);
}
