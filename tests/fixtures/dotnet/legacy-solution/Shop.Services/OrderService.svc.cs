using Shop.Data;

namespace Shop.Services
{
    public class OrderService : IOrderService
    {
        private readonly OrderStore _store = new OrderStore();

        public decimal GetTotal(int orderId)
        {
            var total = _store.Total(orderId);
            if (total < 0m)
            {
                return 0m;
            }
            return total;
        }
    }
}
