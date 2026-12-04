using System.Net.Http;

namespace LegacyOrders.Services
{
    public static class BillingClient
    {
        private const string BaseUrl = "http://billing.internal";
        private static readonly HttpClient Http = new HttpClient();

        public static void RequestInvoice(int orderId)
        {
            var body = new StringContent("{\"order_id\": " + orderId + "}");
            Http.PostAsync(BaseUrl + "/api/invoice", body).Wait();
        }
    }
}
