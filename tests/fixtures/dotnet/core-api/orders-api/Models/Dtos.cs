using System.ComponentModel.DataAnnotations;
using OrdersApi.Data;

namespace OrdersApi.Models;

public record QuoteDto(
    decimal UnitPrice, int Quantity, decimal Subtotal, decimal Discount, decimal Tax,
    decimal Total, string? Note);

public record OrderLineDto(string Sku, string Product, int Quantity, decimal UnitPrice,
    decimal LineTotal);

public record OrderDto(int Id, string Customer, string Status, decimal Total, string? Note,
    DateTime CreatedAt, List<OrderLineDto> Lines)
{
    public static OrderDto From(Order o) => new(
        o.Id,
        o.Customer?.Name ?? "",
        o.Status,
        o.Total,
        o.Note,
        o.CreatedAt,
        o.Lines.OrderBy(l => l.Id)
            .Select(l => new OrderLineDto(l.Product?.Sku ?? "", l.Product?.Name ?? "", l.Quantity,
                l.UnitPrice, l.UnitPrice * l.Quantity))
            .ToList());
}

public class CreateOrderRequest
{
    [Required]
    public int? CustomerId { get; set; }

    [Required, MinLength(1)]
    public List<OrderLineRequest> Lines { get; set; } = new();

    [MaxLength(200)]
    public string? Note { get; set; }
}

public class OrderLineRequest
{
    [Required]
    public string Sku { get; set; } = "";

    [Range(1, 1000)]
    public int Quantity { get; set; }
}

public record CustomerStatsDto(int CustomerId, string Name, int Orders, decimal LifetimeValue,
    decimal AverageOrder, DateTime? LastOrder, string MemberSince);
