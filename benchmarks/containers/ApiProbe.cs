using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.Routing;
#if WEB_APP
using EntryPoint = Microsoft.eShopWeb.Web.Pages.IndexModel;
#else
using EntryPoint = Microsoft.eShopWeb.PublicApi.AuthEndpoints.AuthenticateEndpoint;
#endif
using Microsoft.Extensions.DependencyInjection;

using var app = new WebApplicationFactory<EntryPoint>();
var routes = app.Services.GetRequiredService<EndpointDataSource>().Endpoints.OfType<RouteEndpoint>();
foreach (var route in routes) {
    var metadata = route.Metadata.GetMetadata<IHttpMethodMetadata>();
    if (metadata == null) continue;
    foreach (var verb in metadata.HttpMethods)
        Console.WriteLine($"DV\t{verb}\t/{route.RoutePattern.RawText.TrimStart('/')}");
}
