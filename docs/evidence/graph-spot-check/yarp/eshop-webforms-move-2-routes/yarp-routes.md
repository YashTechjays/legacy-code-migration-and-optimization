# YARP routes: eshop-webforms

14 routes from 10 endpoint handlers in 1 web unit(s); 2 to the migrated app, 12 to legacy; 0 flagged for a person. Unmatched requests go to legacy.

| unit | type | status |
|---|---|---|
| eShopLegacyWebForms | webforms | not migrated |

| path | methods | cluster | unit | kind | handlers | flags |
|---|---|---|---|---|---|---|
| `/` | any | legacy | eShopLegacyWebForms | page | _Default::Page_Load |  |
| `/About.aspx` | any | legacy | eShopLegacyWebForms | page | About::Page_Load |  |
| `/Catalog/Create` | any | legacy | eShopLegacyWebForms | page-route | Create::Create_Click, Create::Page_Load |  |
| `/Catalog/Create.aspx` | any | legacy | eShopLegacyWebForms | page | Create::Create_Click, Create::Page_Load |  |
| `/Catalog/Delete.aspx` | any | legacy | eShopLegacyWebForms | page | Delete::Delete_Click, Delete::Page_Load |  |
| `/Catalog/Delete/{id}` | any | legacy | eShopLegacyWebForms | page-route | Delete::Delete_Click, Delete::Page_Load |  |
| `/Catalog/Details.aspx` | any | legacy | eShopLegacyWebForms | page | Details::Page_Load |  |
| `/Catalog/Details/{id}` | any | legacy | eShopLegacyWebForms | page-route | Details::Page_Load |  |
| `/Catalog/Edit.aspx` | any | migrated | eShopLegacyWebForms | page | Edit::Page_Load, Edit::Save_Click |  |
| `/Catalog/Edit/{id}` | any | migrated | eShopLegacyWebForms | page-route | Edit::Page_Load, Edit::Save_Click |  |
| `/Contact.aspx` | any | legacy | eShopLegacyWebForms | page | Contact::Page_Load |  |
| `/Default` | any | legacy | eShopLegacyWebForms | page-route | _Default::Page_Load |  |
| `/Default.aspx` | any | legacy | eShopLegacyWebForms | page | _Default::Page_Load |  |
| `/Default/index/{index}/size/{size}` | any | legacy | eShopLegacyWebForms | page-route | _Default::Page_Load |  |
