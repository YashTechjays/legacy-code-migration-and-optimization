using System.Globalization;
using MySqlConnector;
using OrdersApi.Models;

namespace OrdersApi.Services;

public interface ICustomerStats
{
    Task<CustomerStatsDto?> ForCustomer(int id, bool includeOpen);
}

// Plain ADO.NET (no EF): the SQL text is the contract.
public class CustomerStats : ICustomerStats
{
    private readonly string _connectionString;

    public CustomerStats(IConfiguration configuration) =>
        _connectionString = configuration.GetConnectionString("Shop")!;

    public async Task<CustomerStatsDto?> ForCustomer(int id, bool includeOpen)
    {
        await using var conn = new MySqlConnection(_connectionString);
        await conn.OpenAsync();
        await using var cmd = new MySqlCommand(
            "SELECT c.name, c.created_at, COUNT(o.id), COALESCE(SUM(o.total), 0), MAX(o.created_at) " +
            "FROM customers c LEFT JOIN orders o ON o.customer_id = c.id " +
            "AND (@open = 1 OR o.status <> 'open') " +
            "WHERE c.id = @id GROUP BY c.id, c.name, c.created_at", conn);
        cmd.Parameters.AddWithValue("@id", id);
        cmd.Parameters.AddWithValue("@open", includeOpen ? 1 : 0);
        await using var r = await cmd.ExecuteReaderAsync();
        if (!await r.ReadAsync())
            return null;
        var count = Convert.ToInt32(r.GetInt64(2));
        var sum = r.GetDecimal(3);
        DateTime? last = r.IsDBNull(4) ? null : r.GetDateTime(4);
        var average = count == 0 ? 0m : Math.Round(sum / count, 2);
        return new CustomerStatsDto(id, r.GetString(0), count, sum, average, last,
            r.GetDateTime(1).ToString("dd MMM yyyy", CultureInfo.InvariantCulture));
    }
}
