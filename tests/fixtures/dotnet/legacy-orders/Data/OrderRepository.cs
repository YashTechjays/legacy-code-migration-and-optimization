using System.Data.SqlClient;

namespace LegacyOrders.Data
{
    public class OrderRepository
    {
        private const string SelectOrder =
            "SELECT o.id, o.total, c.name FROM " + Tables.Orders + " o JOIN " + Tables.Customers + " c ON c.id = o.customer_id WHERE o.id = @id";

        public OrderDto Find(int id)
        {
            using (var cmd = new SqlCommand(SelectOrder, Db.Open()))
            {
                cmd.Parameters.AddWithValue("@id", id);
                return OrderDto.From(cmd.ExecuteReader());
            }
        }

        public int Insert(OrderDto dto)
        {
            var sql = $"INSERT INTO {Tables.Orders} (customer_id, total) VALUES (@c, @t)";
            using (var cmd = new SqlCommand(sql, Db.Open()))
            {
                return (int)cmd.ExecuteScalar();
            }
        }

        public void Purge(string table)
        {
            var sql = "DELETE FROM " + table + " WHERE created_at < @cutoff";
            new SqlCommand(sql, Db.Open()).ExecuteNonQuery();
        }
    }
}
