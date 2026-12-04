using System.Data.Entity;
using System.Linq;
using LegacyOrders.Data;

namespace LegacyOrders.Services
{
    // WCF service (OrderService.svc). Only PlaceOrder is an operation; Dispose is not.
    public class OrderService : IOrderService
    {
        private readonly ShopContext ctx = new ShopContext();

        public int PlaceOrder(int customerId)
        {
            var customer = ctx.Customers.First(c => c.Id == customerId);
            var order = new Order();
            ctx.Orders.Add(order);
            ctx.Entry(customer).State = EntityState.Modified;
            ctx.AuditEntries.Add(new AuditEntry());
            ctx.SaveChanges();
            return order.Id;
        }

        public void Dispose()
        {
            ctx.Dispose();
        }
    }
}
