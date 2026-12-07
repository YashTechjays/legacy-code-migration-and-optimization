using System.ComponentModel.DataAnnotations.Schema;

namespace OrdersApi.Data;

[Table("customers")]
public class Customer
{
    [Column("id")] public int Id { get; set; }
    [Column("name")] public string Name { get; set; } = "";
    [Column("email")] public string? Email { get; set; }
    [Column("created_at")] public DateTime CreatedAt { get; set; }
}

[Table("products")]
public class Product
{
    [Column("id")] public int Id { get; set; }
    [Column("sku")] public string Sku { get; set; } = "";
    [Column("name")] public string Name { get; set; } = "";
    [Column("unit_price")] public decimal UnitPrice { get; set; }
    [Column("tax_rate")] public decimal TaxRate { get; set; }
}

[Table("orders")]
public class Order
{
    [Column("id")] public int Id { get; set; }
    [Column("customer_id")] public int CustomerId { get; set; }
    [Column("status")] public string Status { get; set; } = "";
    [Column("total")] public decimal Total { get; set; }
    [Column("note")] public string? Note { get; set; }
    [Column("created_at")] public DateTime CreatedAt { get; set; }

    public Customer? Customer { get; set; }
    public List<OrderLine> Lines { get; set; } = new();
}

[Table("order_lines")]
public class OrderLine
{
    [Column("id")] public int Id { get; set; }
    [Column("order_id")] public int OrderId { get; set; }
    [Column("product_id")] public int ProductId { get; set; }
    [Column("quantity")] public int Quantity { get; set; }
    [Column("unit_price")] public decimal UnitPrice { get; set; }

    public Product? Product { get; set; }
}
