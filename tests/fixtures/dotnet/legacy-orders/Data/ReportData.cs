using System.Data;
using System.Data.SqlClient;

namespace LegacyOrders.Data
{
    public class ReportData
    {
        public DataTable Monthly(int year)
        {
            var cmd = new SqlCommand("dbo.usp_MonthlyRevenue", Db.Open());
            cmd.CommandType = CommandType.StoredProcedure;
            cmd.Parameters.AddWithValue("@year", year);
            return Db.Fill(cmd);
        }
    }
}
