using System;
using System.Web.UI;
using LegacyOrders.Services;

namespace LegacyOrders.Pages
{
    // Web Forms code-behind for Pages/Checkout.aspx
    public partial class Checkout : Page
    {
        protected void Page_Load(object sender, EventArgs e)
        {
        }

        protected void btnPay_Click(object sender, EventArgs e)
        {
            new OrderService().PlaceOrder(1);
        }
    }
}
