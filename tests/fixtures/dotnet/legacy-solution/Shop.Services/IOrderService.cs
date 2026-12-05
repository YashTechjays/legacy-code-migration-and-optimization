using System.ServiceModel;

namespace Shop.Services
{
    [ServiceContract]
    public interface IOrderService
    {
        [OperationContract]
        decimal GetTotal(int orderId);
    }
}
