using System.Configuration;
using System.Data.SqlClient;
using Shop.Core;

namespace Shop.Data
{
    public class OrderStore
    {
        static string ConnectionString()
        {
            return ConfigurationManager.ConnectionStrings["Shop"].ConnectionString;
        }

        public void Save(Order order)
        {
            using (var conn = new SqlConnection(ConnectionString()))
            using (var cmd = new SqlCommand("INSERT INTO orders (id, customer, total) VALUES (@id, @c, @t)", conn))
            {
                cmd.Parameters.AddWithValue("@id", order.Id);
                cmd.Parameters.AddWithValue("@c", order.Customer);
                cmd.Parameters.AddWithValue("@t", order.Total);
                conn.Open();
                cmd.ExecuteNonQuery();
            }
        }

        public decimal Total(int id)
        {
            using (var conn = new SqlConnection(ConnectionString()))
            using (var cmd = new SqlCommand("SELECT total FROM orders WHERE id = @id", conn))
            {
                cmd.Parameters.AddWithValue("@id", id);
                conn.Open();
                return (decimal)cmd.ExecuteScalar();
            }
        }
    }
}
