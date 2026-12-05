using NUnit.Framework;
using Shop.Core;

namespace Shop.Core.Tests
{
    [TestFixture]
    public class PriceCalculatorTests
    {
        [Test]
        public void SmallOrderIsNotDiscounted()
        {
            var order = new Order();
            order.Lines.Add(40m);
            order.Lines.Add(10.005m);
            Assert.AreEqual(50.01m, new PriceCalculator().Total(order));
        }

        [Test]
        public void LargeOrderGetsTenPercentOff()
        {
            var order = new Order();
            order.Lines.Add(200m);
            Assert.AreEqual(180m, new PriceCalculator().Total(order));
        }

        [TestCase(2.345, 2.35)]
        [TestCase(2.344, 2.34)]
        public void RoundsHalfAwayFromZero(decimal amount, decimal expected)
        {
            Assert.AreEqual(expected, new PriceCalculator().Round(amount));
        }
    }
}
