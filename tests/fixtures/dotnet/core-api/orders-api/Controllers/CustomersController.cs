using Microsoft.AspNetCore.Mvc;
using OrdersApi.Services;

namespace OrdersApi.Controllers;

[ApiController]
[Route("api/customers")]
public class CustomersController : ControllerBase
{
    private readonly ICustomerStats _stats;

    public CustomersController(ICustomerStats stats) => _stats = stats;

    [HttpGet("{id:int}/stats")]
    public async Task<IActionResult> Stats(int id, [FromQuery] bool includeOpen = true)
    {
        var s = await _stats.ForCustomer(id, includeOpen);
        if (s is null)
            return NotFound(new { error = "no such customer", id });
        return Ok(s);
    }
}
