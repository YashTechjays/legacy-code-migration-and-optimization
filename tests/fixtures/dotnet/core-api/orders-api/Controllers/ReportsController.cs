using System.Globalization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using OrdersApi.Data;

namespace OrdersApi.Controllers;

[ApiController]
[Route("api/reports")]
public class ReportsController : ControllerBase
{
    private static readonly string[] Cultures = { "en-US", "de-DE", "fr-FR" };
    private readonly ShopDbContext _db;

    public ReportsController(ShopDbContext db) => _db = db;

    // Revenue per order status in [from, to), labels formatted for the caller's culture.
    [HttpGet("sales")]
    public async Task<IActionResult> Sales([FromQuery] DateTime from, [FromQuery] DateTime? to,
        [FromQuery] string culture = "en-US")
    {
        if (!Cultures.Contains(culture))
            return BadRequest(new { error = $"unsupported culture {culture}" });
        var ci = CultureInfo.GetCultureInfo(culture);
        var end = to ?? from.AddDays(30);
        if (end <= from)
            return BadRequest(new { error = "to must be after from" });
        var rows = await _db.Orders
            .Where(o => o.CreatedAt >= from && o.CreatedAt < end)
            .GroupBy(o => o.Status)
            .Select(g => new { Status = g.Key, Orders = g.Count(), Revenue = g.Sum(o => o.Total) })
            .ToListAsync();
        rows = rows.OrderByDescending(r => r.Revenue).ThenBy(r => r.Status).ToList();
        var total = rows.Sum(r => r.Revenue);
        return Ok(new
        {
            Period = $"{from.ToString("d", ci)} - {end.ToString("d", ci)}",
            Groups = rows.Select(r => new
            {
                r.Status,
                r.Orders,
                r.Revenue,
                Share = total == 0 ? 0m : Math.Round(r.Revenue / total * 100m, 1),
                Label = r.Revenue.ToString("N2", ci),
            }),
            Total = total,
            TotalLabel = total.ToString("C", ci),
        });
    }
}
