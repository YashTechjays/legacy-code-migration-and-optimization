using System.Collections.Generic;
using System.Web.Script.Serialization;
using Shop.Core;

namespace Shop.Export
{
    // Exports an order as JSON for the legacy partner feed. The partner parses the exact
    // text, so property names and number format must not change.
    public class OrderExporter
    {
        public string ToJson(Order order)
        {
            var payload = new Dictionary<string, object>
            {
                { "id", order.Id },
                { "customer", order.Customer },
                { "total", order.Total },
                { "lines", order.Lines.Count },
            };
            return new JavaScriptSerializer().Serialize(payload);
        }

        public Order FromJson(string json)
        {
            var data = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(json);
            return new Order
            {
                Id = (int)data["id"],
                Customer = (string)data["customer"],
                Total = System.Convert.ToDecimal(data["total"]),
            };
        }
    }
}
