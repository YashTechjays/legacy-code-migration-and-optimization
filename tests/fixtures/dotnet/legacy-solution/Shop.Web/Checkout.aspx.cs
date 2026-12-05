using System;
using System.Web.UI;
using Acme.Legacy;
using Newtonsoft.Json;
using Shop.Common;
using Shop.Core;
using Shop.Data;

namespace Shop.Web
{
    public partial class Checkout : Page
    {
        protected void Page_Load(object sender, EventArgs e)
        {
            var order = new Order { Id = 42, Customer = Request.QueryString["customer"] };
            order.Total = new PriceCalculator().Total(order);
            var slug = Text.Slug(order.Customer);
            new OrderStore().Save(order);
            Gateway.Charge(order.Id, order.Total); // binary-only DLL, not in the repo
            Response.Write(JsonConvert.SerializeObject(new { order.Id, slug }));
        }
    }
}
