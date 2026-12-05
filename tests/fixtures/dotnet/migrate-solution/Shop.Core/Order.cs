using System.Collections.Generic;

namespace Shop.Core
{
    public class Order
    {
        public int Id { get; set; }
        public string Customer { get; set; }
        public List<decimal> Lines { get; } = new List<decimal>();
        public decimal Total { get; set; }
    }
}
