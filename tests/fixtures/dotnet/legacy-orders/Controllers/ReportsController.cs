using System;
using System.Web.Mvc;
using LegacyOrders.Data;

namespace LegacyOrders.Controllers
{
    // No attribute routes: conventional MVC routing, {controller}/{action}.
    public class ReportsController : Controller
    {
        public ActionResult Monthly()
        {
            var rows = new ReportData().Monthly(DateTime.Now.Year);
            return View(rows);
        }
    }
}
