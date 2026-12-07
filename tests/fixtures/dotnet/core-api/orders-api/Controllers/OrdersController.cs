using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using OrdersApi.Data;
using OrdersApi.Models;
using OrdersApi.Services;

namespace OrdersApi.Controllers;

[ApiController]
[Route("api/orders")]
public class OrdersController : ControllerBase
{
    private readonly ShopDbContext _db;
    private readonly IPricing _pricing;

    public OrdersController(ShopDbContext db, IPricing pricing)
    {
        _db = db;
        _pricing = pricing;
    }

    [HttpGet("{id:int}")]
    public async Task<ActionResult<OrderDto>> Get(int id)
    {
        var order = await _db.Orders
            .Include(o => o.Customer)
            .Include(o => o.Lines).ThenInclude(l => l.Product)
            .AsNoTracking()
            .FirstOrDefaultAsync(o => o.Id == id);
        if (order is null)
            return NotFound();
        return OrderDto.From(order);
    }

    [HttpPost]
    public async Task<ActionResult<OrderDto>> Create([FromBody] CreateOrderRequest req)
    {
        var customer = await _db.Customers.FindAsync(req.CustomerId);
        if (customer is null)
            return NotFound(new { error = "customer not found", customerId = req.CustomerId });
        var skus = req.Lines.Select(l => l.Sku).Distinct().ToList();
        var products = await _db.Products.Where(p => skus.Contains(p.Sku))
            .ToDictionaryAsync(p => p.Sku);
        var missing = skus.FirstOrDefault(s => !products.ContainsKey(s));
        if (missing is not null)
            return BadRequest(new { error = $"unknown sku {missing}" });
        var order = new Order
        {
            CustomerId = customer.Id,
            Customer = customer,
            Status = "new",
            Note = req.Note,
            CreatedAt = DateTime.UtcNow,
        };
        foreach (var line in req.Lines)
        {
            var p = products[line.Sku];
            order.Lines.Add(new OrderLine
            {
                ProductId = p.Id,
                Product = p,
                Quantity = line.Quantity,
                UnitPrice = _pricing.GrossUnit(p.UnitPrice, p.TaxRate),
            });
        }
        order.Total = order.Lines.Sum(l => l.UnitPrice * l.Quantity);
        _db.Orders.Add(order);
        await _db.SaveChangesAsync();
        return CreatedAtAction(nameof(Get), new { id = order.Id }, OrderDto.From(order));
    }
}
