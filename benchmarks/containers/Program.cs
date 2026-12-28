using System.Reflection;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.eShopWeb.Web.Pages;
using Microsoft.Extensions.DependencyInjection;

// Boot the upstream entry point with TestServer. No service replacements.
using var app = new WebApplicationFactory<IndexModel>();
using var scope = app.Services.CreateScope();
using var other = app.Services.CreateScope();
object owner = ActivatorUtilities.CreateInstance<IndexModel>(scope.ServiceProvider);
for (int i = 0; i < 2; ++i)
{
    var type = owner.GetType();
    var field = type.GetField("_catalogViewModelService", BindingFlags.Instance | BindingFlags.NonPublic);
    var provider = field.GetValue(owner);
    if (!ReferenceEquals(provider, scope.ServiceProvider.GetRequiredService(field.FieldType))
        || ReferenceEquals(provider, other.ServiceProvider.GetRequiredService(field.FieldType)))
        throw new InvalidOperationException("Unexpected scoped binding");
    Console.WriteLine($"DV\t{type.Name}\t{provider.GetType().Name}");
    owner = provider;
}
