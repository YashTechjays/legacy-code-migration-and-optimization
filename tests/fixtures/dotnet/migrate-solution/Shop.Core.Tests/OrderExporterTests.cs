using NUnit.Framework;
using Shop.Core;
using Shop.Export;

namespace Shop.Core.Tests
{
    [TestFixture]
    public class OrderExporterTests
    {
        [Test]
        public void JsonIsExactlyWhatThePartnerParses()
        {
            var order = new Order { Id = 7, Customer = "Ada", Total = 12.5m };
            order.Lines.Add(12.5m);
            Assert.AreEqual("{\"id\":7,\"customer\":\"Ada\",\"total\":12.5,\"lines\":1}",
                new OrderExporter().ToJson(order));
        }

        [Test]
        public void RoundTrip()
        {
            var order = new OrderExporter().FromJson("{\"id\":3,\"customer\":\"Bo\",\"total\":99.95}");
            Assert.AreEqual(3, order.Id);
            Assert.AreEqual("Bo", order.Customer);
            Assert.AreEqual(99.95m, order.Total);
        }
    }
}
