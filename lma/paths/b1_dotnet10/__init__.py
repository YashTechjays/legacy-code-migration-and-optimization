"""B1: .NET Framework -> .NET 10 LTS (ASP.NET Core). Only the triage rules exist so far."""

from lma.paths.b1_dotnet10.rules import Classified, TriageRules, load_triage_rules

__all__ = ["Classified", "TriageRules", "load_triage_rules"]
