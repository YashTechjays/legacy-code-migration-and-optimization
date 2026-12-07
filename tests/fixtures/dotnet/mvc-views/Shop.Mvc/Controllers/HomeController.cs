using System.Collections.Generic;
using System.Web.Mvc;
using Shop.Mvc.Models;

namespace Shop.Mvc.Controllers
{
    public class HomeController : Controller
    {
        public ActionResult Index()
        {
            ViewBag.Title = "Home";
            return View();
        }

        [HttpGet]
        public ActionResult Contact()
        {
            ViewBag.Topics = new SelectList(new List<string> { "Order", "Refund" });
            return View(new ContactForm());
        }

        [HttpPost]
        [ValidateAntiForgeryToken]
        public ActionResult Contact(ContactForm form)
        {
            if (!ModelState.IsValid)
            {
                ViewBag.Topics = new SelectList(new List<string> { "Order", "Refund" });
                return View(form);
            }
            return RedirectToAction("Index");
        }

        public ActionResult Product(int id)
        {
            return View("Index");
        }

        [ChildActionOnly]
        public ActionResult Menu()
        {
            return PartialView("Menu");
        }
    }
}
