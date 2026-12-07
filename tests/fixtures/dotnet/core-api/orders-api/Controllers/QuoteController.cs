using Microsoft.AspNetCore.Mvc;
using OrdersApi.Models;
using OrdersApi.Services;

namespace OrdersApi.Controllers;

[ApiController]
[Route("api/[controller]")]
public class QuoteController : ControllerBase
{
    private readonly IPricing _pricing;

    public QuoteController(IPricing pricing) => _pricing = pricing;

    // GET /api/quote?price=19.99&qty=3&taxRate=0.0825&discountPct=10
    [HttpGet]
    public ActionResult<QuoteDto> Get([FromQuery] decimal price, [FromQuery] int qty = 1,
        [FromQuery] decimal taxRate = 0.2m, [FromQuery] decimal discountPct = 0m)
    {
        if (qty <= 0)
            return BadRequest(new { error = "qty must be positive" });
        if (price < 0 || discountPct > 100)
            return BadRequest(new { error = "price or discount out of range" });
        return _pricing.Quote(price, qty, taxRate, discountPct);
    }
}
