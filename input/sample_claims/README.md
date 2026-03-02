# Sample Claims for Testing

| File | Claim | Type | Region | Missing Fields | Key Path Tested |
|------|-------|------|--------|----------------|-----------------|
| `clm90452.json` | CLM90452 | Motor Comprehensive | uk | none | Happy path, full APIs |
| `clm10278.json` | CLM10278 | Motor Third Party | uk | email | TP claim type, email API skips (debounce, emailage) |
| `clm33891.json` | CLM33891 | Motor Comprehensive | uk | vehicle | Vehicle API skips (dvla, ava, mot, experian_automotive) |
| `clm55100.json` | CLM55100 | Motor Comprehensive | uk | DOB, phone, email, vehicle | Heavy skip path, sparse data (only full_name + city) |
| `clm67204.json` | CLM67204 | Motor Comprehensive | australia | none | Region filtering, Australian client (pacific_claims_group) |
