using System.Configuration;
using System.Data;
using System.Data.SqlClient;

namespace LegacyOrders.Data
{
    public static class Db
    {
        public static SqlConnection Open()
        {
            var conn = new SqlConnection(ConfigurationManager.ConnectionStrings["Shop"].ConnectionString);
            conn.Open();
            return conn;
        }

        public static DataTable Fill(SqlCommand cmd)
        {
            var table = new DataTable();
            new SqlDataAdapter(cmd).Fill(table);
            return table;
        }
    }

    public class OrderDto
    {
        public int Id { get; set; }
        public decimal Total { get; set; }

        public static OrderDto From(SqlDataReader reader) => new OrderDto();
    }
}
