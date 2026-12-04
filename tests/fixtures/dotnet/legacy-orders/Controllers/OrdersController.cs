using System.Web.Http;
using LegacyOrders.Data;
using LegacyOrders.Services;

namespace LegacyOrders.Controllers
{
    [RoutePrefix("api/orders")]
    public class OrdersController : ApiController
    {
        private readonly OrderRepository _repo = new OrderRepository();

        [HttpGet, Route("{id:int}")]
        public IHttpActionResult Get(int id)
        {
            var order = _repo.Find(id);
            return Ok(order);
        }

        [HttpPost, Route("")]
        public IHttpActionResult Create(OrderDto dto)
        {
            var id = _repo.Insert(dto);
            BillingClient.RequestInvoice(id);
            return Ok(id);
        }
    }
}
