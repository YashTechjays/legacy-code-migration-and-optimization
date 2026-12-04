using System.Data.Entity;
using System.Linq;
using LegacyOrders.Data;

namespace LegacyOrders.Services
{
    [System.ServiceModel.ServiceContract]
    public interface IOrderService
    {
        [System.ServiceModel.OperationContract]
        int PlaceOrder(int customerId);
    }
}
