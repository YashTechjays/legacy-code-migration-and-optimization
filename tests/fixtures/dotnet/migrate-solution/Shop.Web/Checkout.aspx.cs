using System;
using System.Web.UI;
using Shop.Core;

namespace Shop.Web
{
    public partial class Checkout : Page
    {
        protected void Page_Load(object sender, EventArgs e)
        {
            var order = new Order();
            order.Lines.Add(10m);
            Title = new PriceCalculator().Total(order).ToString();
        }
    }
}
