# Web Forms spec (for a person; the agent never migrates Web Forms)

## `src/eShopLegacyWebForms/About.aspx` (page)

- directive: Title=About, MasterPageFile=~/Site.Master, CodeBehind=About.aspx.cs, Inherits=eShopLegacyWebForms.About
- layout: `asp:Content#BodyContent` (line 3)
- handlers: `Page_Load` (src/eShopLegacyWebForms/About.aspx.cs:11-14; page lifecycle)
- data binding / inline expressions: 1 (lines 4)
- page-lifecycle: `src/eShopLegacyWebForms/About.aspx.cs:11`

## `src/eShopLegacyWebForms/Catalog/Create.aspx` (page)

- directive: Title=Create, MasterPageFile=~/Site.Master, CodeBehind=Create.aspx.cs, Inherits=eShopLegacyWebForms.Catalog.Create
- button: `asp:Button` (line 98, OnClick=Create_Click)
- html-server: `a` (line 96)
- input: `asp:TextBox#Name` (line 12), `asp:TextBox#Description` (line 21), `asp:DropDownList#Brand` (line 28), `asp:DropDownList#Type` (line 41), `asp:TextBox#Price` (line 54), `asp:TextBox#Stock` (line 70), `asp:TextBox#Restock` (line 79), `asp:TextBox#Maxstock` (line 88)
- layout: `asp:Content#Create` (line 3)
- validator: `asp:RequiredFieldValidator` (line 13), `asp:RangeValidator` (line 55), `asp:RangeValidator` (line 71), `asp:RangeValidator` (line 80), `asp:RangeValidator` (line 89)
- handlers: `Page_Load` (src/eShopLegacyWebForms/Catalog/Create.aspx.cs:15-18; page lifecycle), `Create_Click` (src/eShopLegacyWebForms/Catalog/Create.aspx.cs:30-50; asp:Button.OnClick)
- model-binding: `src/eShopLegacyWebForms/Catalog/Create.aspx:29`, `src/eShopLegacyWebForms/Catalog/Create.aspx:42`
- page-lifecycle: `src/eShopLegacyWebForms/Catalog/Create.aspx.cs:15`
- redirect: `src/eShopLegacyWebForms/Catalog/Create.aspx.cs:48`

## `src/eShopLegacyWebForms/Catalog/Delete.aspx` (page)

- directive: Title=Delete, MasterPageFile=~/Site.Master, CodeBehind=Delete.aspx.cs, Inherits=eShopLegacyWebForms.Catalog.Delete
- button: `asp:Button` (line 79, OnClick=Delete_Click)
- display: `asp:Image` (line 10), `asp:Label` (line 16), `asp:Label` (line 23), `asp:Label` (line 30), `asp:Label` (line 37), `asp:Label` (line 43), `asp:Label` (line 50), `asp:Label` (line 57), `asp:Label` (line 64), `asp:Label` (line 71)
- html-server: `a` (line 77), `a` (line 86)
- layout: `asp:Content#Delete` (line 3)
- handlers: `Page_Load` (src/eShopLegacyWebForms/Catalog/Delete.aspx.cs:17-25; page lifecycle), `Delete_Click` (src/eShopLegacyWebForms/Catalog/Delete.aspx.cs:27-32; asp:Button.OnClick)
- data binding / inline expressions: 10 (lines 10, 16, 23, 30, 37, 43, 50, 57, 64, 71)
- page-lifecycle: `src/eShopLegacyWebForms/Catalog/Delete.aspx.cs:17`
- redirect: `src/eShopLegacyWebForms/Catalog/Delete.aspx.cs:31`

## `src/eShopLegacyWebForms/Catalog/Details.aspx` (page)

- directive: Title=Details, MasterPageFile=~/Site.Master, CodeBehind=Details.aspx.cs, Inherits=eShopLegacyWebForms.Catalog.Details
- display: `asp:Image` (line 8), `asp:Label` (line 14), `asp:Label` (line 21), `asp:Label` (line 28), `asp:Label` (line 35), `asp:Label` (line 41), `asp:Label` (line 48), `asp:Label` (line 55), `asp:Label` (line 62), `asp:Label` (line 69)
- html-server: `a` (line 76), `a` (line 79)
- layout: `asp:Content#Details` (line 3)
- handlers: `Page_Load` (src/eShopLegacyWebForms/Catalog/Details.aspx.cs:17-24; page lifecycle)
- data binding / inline expressions: 11 (lines 8, 14, 21, 28, 35, 41, 48, 55, 62, 69, 76)
- page-lifecycle: `src/eShopLegacyWebForms/Catalog/Details.aspx.cs:17`

## `src/eShopLegacyWebForms/Catalog/Edit.aspx` (page)

- directive: Title=Edit, MasterPageFile=~/Site.Master, CodeBehind=Edit.aspx.cs, Inherits=eShopLegacyWebForms.Catalog.Edit
- button: `asp:Button` (line 100, OnClick=Save_Click)
- display: `asp:Image` (line 9)
- html-server: `a` (line 98)
- input: `asp:TextBox#Name` (line 15), `asp:TextBox#Description` (line 24), `asp:DropDownList#BrandDropDownList` (line 31), `asp:DropDownList#TypeDropDownList` (line 43), `asp:TextBox#Price` (line 55), `asp:TextBox#PictureFileName` (line 64), `asp:TextBox#Stock` (line 72), `asp:TextBox#Restock` (line 81), `asp:TextBox#Maxstock` (line 90)
- layout: `asp:Content#Edit` (line 3)
- validator: `asp:RequiredFieldValidator` (line 16), `asp:RangeValidator` (line 56), `asp:RangeValidator` (line 73), `asp:RangeValidator` (line 82), `asp:RangeValidator` (line 91)
- handlers: `Page_Load` (src/eShopLegacyWebForms/Catalog/Edit.aspx.cs:18-35; page lifecycle), `Save_Click` (src/eShopLegacyWebForms/Catalog/Edit.aspx.cs:47-68; asp:Button.OnClick)
- data binding / inline expressions: 8 (lines 9, 15, 24, 55, 65, 72, 81, 90)
- page-lifecycle: `src/eShopLegacyWebForms/Catalog/Edit.aspx.cs:18`
- postback: `src/eShopLegacyWebForms/Catalog/Edit.aspx.cs:20`
- redirect: `src/eShopLegacyWebForms/Catalog/Edit.aspx.cs:66`

## `src/eShopLegacyWebForms/Contact.aspx` (page)

- directive: Title=Contact, MasterPageFile=~/Site.Master, CodeBehind=Contact.aspx.cs, Inherits=eShopLegacyWebForms.Contact
- layout: `asp:Content#BodyContent` (line 3)
- handlers: `Page_Load` (src/eShopLegacyWebForms/Contact.aspx.cs:11-14; page lifecycle)
- data binding / inline expressions: 1 (lines 4)
- page-lifecycle: `src/eShopLegacyWebForms/Contact.aspx.cs:11`

## `src/eShopLegacyWebForms/Default.aspx` (page)

- directive: Title=Home Page, MasterPageFile=~/Site.Master, CodeBehind=Default.aspx.cs, Inherits=eShopLegacyWebForms._Default
- data: `asp:ListView#productList` (line 12)
- display: `asp:PlaceHolder#itemPlaceHolder` (line 46), `asp:HyperLink` (line 102), `asp:HyperLink` (line 106), `asp:HyperLink` (line 110), `asp:HyperLink#PaginationPrevious` (line 123), `asp:HyperLink#PaginationNext` (line 130)
- html-server: `a` (line 7)
- layout: `asp:Content#CatalogList` (line 3)
- handlers: `Page_Load` (src/eShopLegacyWebForms/Default.aspx.cs:22-41; page lifecycle)
- data binding / inline expressions: 18 (lines 7, 53, 58, 63, 68, 73, 78, 83, 88, 93, 98, 102, 106, 110, 127, 127, 127, 127)
- page-lifecycle: `src/eShopLegacyWebForms/Default.aspx.cs:22`

## `src/eShopLegacyWebForms/Site.Master` (master)

- directive: 
- display: `asp:PlaceHolder` (line 11), `asp:Label#SessionInfoLabel` (line 70)
- html-server: `head` (line 6), `form` (line 20), `a` (line 44)
- layout: `asp:ScriptManager` (line 21), `asp:ContentPlaceHolder#MainContent` (line 57)
- other: `asp:ScriptReference` (line 25), `asp:ScriptReference` (line 26), `asp:ScriptReference` (line 27), `asp:ScriptReference` (line 28), `asp:ScriptReference` (line 29), `asp:ScriptReference` (line 30), `asp:ScriptReference` (line 31), `asp:ScriptReference` (line 32), `asp:ScriptReference` (line 33), `asp:ScriptReference` (line 34), `asp:ScriptReference` (line 35), `asp:ScriptReference` (line 36), `asp:ScriptReference` (line 37)
- user-control: `webopt:BundleReference` (line 15)
- data binding / inline expressions: 2 (lines 9, 12)

## `src/eShopLegacyWebForms/Site.Mobile.Master` (master)

- directive: CodeBehind=Site.Mobile.master.cs, Inherits=eShopLegacyWebForms.Site_Mobile
- html-server: `head` (line 6), `form#form1` (line 12)
- layout: `asp:ContentPlaceHolder#HeadContent` (line 9), `asp:ContentPlaceHolder#FeaturedContent` (line 15), `asp:ContentPlaceHolder#MainContent` (line 17)
- user-control: `friendlyUrls:ViewSwitcher` (line 19)
- handlers: `Page_Load` (src/eShopLegacyWebForms/Site.Mobile.master.cs:12-15; page lifecycle)
- page-lifecycle: `src/eShopLegacyWebForms/Site.Mobile.master.cs:12`

## `src/eShopLegacyWebForms/ViewSwitcher.ascx` (control)

- directive: CodeBehind=ViewSwitcher.ascx.cs, Inherits=eShopLegacyWebForms.ViewSwitcher
- handlers: `Page_Load` (src/eShopLegacyWebForms/ViewSwitcher.ascx.cs:20-41; page lifecycle)
- data binding / inline expressions: 3 (lines 3, 3, 3)
- page-lifecycle: `src/eShopLegacyWebForms/ViewSwitcher.ascx.cs:20`
