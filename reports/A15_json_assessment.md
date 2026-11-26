# A15 — JSON Source-File Assessment (READ-ONLY)

**Generated (UTC):** 2026-11-23T12:44:48.063905+00:00
**Source list:** A14 unregistered `.json` files (30 files)
**DATA_ROOT:** `D:\data`

## 1. Overall findings

- All **30** files live under `raw/itr_downloads/*/General/` and are named `ITR-*_Main*.json` (Income-tax e-filing **main schemas**).
- Valid JSON: **30/30**
- Invalid JSON: **0**
- No JSON content values (field text, personal data) are reproduced in this report — only structural metadata.
- Filenames and key patterns indicate **CBDT ITR form JSON Schema** definitions (machine-readable form structure), not firm invoice ledgers or client records.

## 2. Counts by classification

| Classification | Count |
|---|---:|
| `KNOWLEDGE_DATA` | 30 |

## 3. File-by-file assessment

### `raw/itr_downloads/2021-22/General/ITR-1_2021-22_MainSchema_V1.6.json`

- Size: **86558** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **344**; max depth: **10**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|allOf|description|default|additionalProperties|properties|required|pattern|maxLength|exclusiveMaximum|enum|minLength|items|minItems|DoneeWithPan|EmployerOrDeductorOrCollectDetl|Refund|Total|AddressDetail|ITR|ITR1|CreationInfo|Form_ITR1|PersonalInfo|FilingStatus|PartA_139_8A|ITR1_IncomeDeductions|ITR1_TaxComputation|TaxPaid|PartB-ATI|Schedule80G|Schedule80GGA|Schedule80D|TDSonSalaries|TDSonOthThanSals|ScheduleTDS3Dtls`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|DOB|AadhaarCardNo|BankAccountDtls|DoneeWithPan|DoneePAN|AssesseeVerPAN|CountryCodeMobile|MobileNo|EmailAddress|DoneeWithPanName|PANofTenant|AadhaarofTenant|IFSCCode|BankAccountNo
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2021-22/General/ITR-2_2021-22_MainSchema_V1.6.json`

- Size: **304343** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1037**; max depth: **14**; deeply nested: **False**
- Top keys (names only): `type|maximum|$ref|minimum|exclusiveMinimum|default|allOf|additionalProperties|properties|required|description|maxLength|minLength|pattern|enum|items|exclusiveMaximum|CountryCode|minItems|multipleOf|CountryName|ZipCode|IncCYLA|IncBFLA|FullConsideration|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|CarryFwdLossDetail|StateCode|PinCode|DeductSec48|CapgainonAssets|CurrYearIncome|CurrYrCapGain|OthNatOfInc|OthAmount|PAN`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|BankAccountDtls|AssesseeVerPAN|CoOwnersSNo|PAN_CoOwner|Aadhaar_CoOwner|PANofTenant|AadhaarofTenant
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2021-22/General/ITR-3_2021-22_MainSchema_V1.7_0.json`

- Size: **567355** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1829**; max depth: **14**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|default|additionalProperties|properties|required|allOf|description|maxLength|pattern|minLength|enum|items|minItems|exclusiveMaximum|Sch80DeductAmtDtls|CountryCode|Sch80LocOrDescCode|multipleOf|CountryName|ZipCode|IncCYLA|IncBFLA|maxItems|CapgainonAssets|CarryFwdLossDetail|DepreciationDetail|DeductUs35|FullConsideration|Amount|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|StateCode|PinCode`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AudFrmPAN|AudFrmAadhaar|NonResOtherCompany|Aadhaar|OthersPANNotAvlblDtl|OthersPANNotAvlblDtlTotal|BusOrProfessnExp
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2021-22/General/ITR-4_2021-22_MainSchema_V1.6_0.json`

- Size: **115588** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **397**; max depth: **12**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|allOf|description|additionalProperties|properties|default|required|pattern|maxLength|enum|exclusiveMaximum|minLength|items|minItems|DoneeWithPan|Description|maxItems|StateCode|Refund|Total|EmployerOrDeductorOrCollectDetl|CityOrTownOrDistrict|PinCode|NameOfBusiness|ITR|ITR4|CreationInfo|Form_ITR4|PersonalInfo|FilingStatus|PartA_139_8A|IncomeDeductions|TaxComputation|TaxPaid|PartB-ATI|Schedule80G`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|DOB|AadhaarCardNo|RepPAN|RepAadhaar|BankAccountDtls|DoneeWithPan|DoneeWithPanName|DoneePAN|AssesseeVerPAN|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|PANofTenant|AadhaarofTenant|IFSCCode|BankAccountNo
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2021-22/General/ITR-4_2021-22_MainSchema_V1.6_1.json`

- Size: **115588** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **397**; max depth: **12**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|allOf|description|additionalProperties|properties|default|required|pattern|maxLength|enum|exclusiveMaximum|minLength|items|minItems|DoneeWithPan|Description|maxItems|StateCode|Refund|Total|EmployerOrDeductorOrCollectDetl|CityOrTownOrDistrict|PinCode|NameOfBusiness|ITR|ITR4|CreationInfo|Form_ITR4|PersonalInfo|FilingStatus|PartA_139_8A|IncomeDeductions|TaxComputation|TaxPaid|PartB-ATI|Schedule80G`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|DOB|AadhaarCardNo|RepPAN|RepAadhaar|BankAccountDtls|DoneeWithPan|DoneeWithPanName|DoneePAN|AssesseeVerPAN|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|PANofTenant|AadhaarofTenant|IFSCCode|BankAccountNo
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2022-23/General/ITR-1_2022_Main_V1.2.json`

- Size: **86699** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **358**; max depth: **10**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|allOf|description|default|additionalProperties|properties|required|pattern|maxLength|exclusiveMaximum|enum|minLength|items|minItems|DoneeWithPan|EmployerOrDeductorOrCollectDetl|Refund|Total|AddressDetail|ITR|ITR1|CreationInfo|Form_ITR1|PersonalInfo|FilingStatus|PartA_139_8A|ITR1_IncomeDeductions|ITR1_TaxComputation|TaxPaid|PartB-ATI|Schedule80G|Schedule80GGA|Schedule80D|TDSonSalaries|TDSonOthThanSals|ScheduleTDS3Dtls`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|DOB|AadhaarCardNo|BankAccountDtls|DoneeWithPan|DoneePAN|AssesseeVerPAN|CountryCodeMobile|MobileNo|EmailAddress|DoneeWithPanName|PANofTenant|AadhaarofTenant|IFSCCode|BankAccountNo
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2022-23/General/ITR-2_2022_Main_V1.2.json`

- Size: **311118** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1078**; max depth: **14**; deeply nested: **False**
- Top keys (names only): `type|maximum|$ref|minimum|exclusiveMinimum|default|allOf|additionalProperties|properties|description|required|maxLength|pattern|minLength|enum|items|exclusiveMaximum|minItems|multipleOf|CountryName|CountryCodeExcludingIndia|ZipCode|IncCYLA|IncBFLA|FullConsideration|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|CarryFwdLossDetail|StateCode|PinCode|DeductSec48|CapgainonAssets|CurrYearIncome|CurrYrCapGain|CountryCode|OthNatOfInc|OthAmount`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|BankAccountDtls|AssesseeVerPAN|CoOwnersSNo|PAN_CoOwner|Aadhaar_CoOwner|PANofTenant|AadhaarofTenant
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2022-23/General/ITR-3_2022_Main_V1.3.json`

- Size: **928764** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1878**; max depth: **14**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|default|$ref|additionalProperties|properties|required|allOf|description|maxLength|pattern|minLength|enum|items|exclusiveMaximum|minItems|multipleOf|CountryName|Sch80DeductAmtDtls|CountryCodeExcludingIndia|ZipCode|IncCYLA|IncBFLA|Sch80LocOrDescCode|maxItems|CarryFwdLossDetail|CapgainonAssets|DepreciationDetail|DeductUs35|FullConsideration|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|StateCode|PinCode|Amount`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AudFrmPAN|AudFrmAadhaar|NonResOtherCompany|Aadhaar|OthersPANNotAvlblDtl|OthersPANNotAvlblDtlTotal|BusOrProfessnExp
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2022-23/General/ITR-4_2022_Main_V1.2.json`

- Size: **119698** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **413**; max depth: **12**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|allOf|description|additionalProperties|properties|default|required|pattern|maxLength|enum|exclusiveMaximum|minLength|items|minItems|DoneeWithPan|Description|maxItems|StateCode|Refund|Total|EmployerOrDeductorOrCollectDetl|CityOrTownOrDistrict|PinCode|NameOfBusiness|ITR|ITR4|CreationInfo|Form_ITR4|PersonalInfo|FilingStatus|PartA_139_8A|IncomeDeductions|TaxComputation|TaxPaid|PartB-ATI|Schedule80G`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|DOB|AadhaarCardNo|RepPAN|RepAadhaar|BankAccountDtls|DoneeWithPan|DoneeWithPanName|DoneePAN|AssesseeVerPAN|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|PANofTenant|AadhaarofTenant|IFSCCode|BankAccountNo
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2023-24/General/ITR-1_2023_Main_V1.2.json`

- Size: **105090** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **358**; max depth: **10**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|allOf|description|default|additionalProperties|properties|required|pattern|maxLength|exclusiveMaximum|enum|minLength|items|minItems|DoneeWithPan|EmployerOrDeductorOrCollectDetl|Refund|Total|AddressDetail|ITR|ITR1|CreationInfo|Form_ITR1|PersonalInfo|FilingStatus|PartA_139_8A|ITR1_IncomeDeductions|ITR1_TaxComputation|TaxPaid|PartB-ATI|Schedule80G|Schedule80GGA|Schedule80D|TDSonSalaries|TDSonOthThanSals|ScheduleTDS3Dtls`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|DOB|AadhaarCardNo|BankAccountDtls|DoneeWithPan|DoneePAN|AssesseeVerPAN|CountryCodeMobile|MobileNo|EmailAddress|DoneeWithPanName|PANofTenant|AadhaarofTenant|IFSCCode|BankAccountNo
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2023-24/General/ITR-2_2023_Main_V1.3.json`

- Size: **324760** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1106**; max depth: **14**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|$ref|exclusiveMinimum|default|allOf|additionalProperties|properties|description|required|maxLength|pattern|minLength|enum|items|exclusiveMaximum|minItems|multipleOf|CountryName|CountryCodeExcludingIndia|ZipCode|IncCYLA|IncBFLA|FullConsideration|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|CarryFwdLossDetail|StateCode|PinCode|DeductSec48|CapgainonAssets|CurrYearIncome|CurrYrCapGain|AssessmentYear|CountryCode|DateofTransfer`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|BankAccountDtls|AssesseeVerPAN|CoOwnersSNo|PAN_CoOwner|Aadhaar_CoOwner|PANofTenant|AadhaarofTenant
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2023-24/General/ITR-3_2023_Main_V1.3.json`

- Size: **602264** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1921**; max depth: **14**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|default|$ref|additionalProperties|properties|required|allOf|description|maxLength|pattern|minLength|enum|items|exclusiveMaximum|minItems|multipleOf|CountryName|CountryCodeExcludingIndia|ZipCode|IncCYLA|IncBFLA|Sch80DeductAmtDtls|maxItems|Sch80LocOrDescCode|CarryFwdLossDetail|CapgainonAssets|DepreciationDetail|DeductUs35|FullConsideration|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|AssessmentYear|StateCode|PinCode`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AudFrmPAN|AudFrmAadhaar|NonResOtherCompany|Aadhaar|OthersPANNotAvlblDtl|OthersPANNotAvlblDtlTotal|BusOrProfessnExp
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2023-24/General/ITR-4_2023_Main_V1.2.json`

- Size: **188496** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **420**; max depth: **12**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|allOf|default|description|additionalProperties|properties|required|pattern|maxLength|enum|exclusiveMaximum|minLength|items|minItems|DoneeWithPan|Description|AssessmentYear|StateCode|Refund|Total|EmployerOrDeductorOrCollectDetl|CityOrTownOrDistrict|PinCode|NameOfBusiness|ITR|ITR4|CreationInfo|Form_ITR4|PersonalInfo|FilingStatus|PartA_139_8A|IncomeDeductions|TaxComputation|TaxPaid|PartB-ATI|Schedule80G`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|DOB|AadhaarCardNo|RepPAN|RepAadhaar|BankAccountDtls|DoneeWithPan|DoneeWithPanName|DoneePAN|AssesseeVerPAN|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|PANofTenant|AadhaarofTenant|IFSCCode|BankAccountNo
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2023-24/General/ITR-5_2023_Main_V1.3.json`

- Size: **954179** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1822**; max depth: **15**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|default|$ref|additionalProperties|properties|required|allOf|description|pattern|maxLength|enum|minLength|items|minItems|multipleOf|exclusiveMaximum|Sch80DeductAmtDtls|CountryName|Sch80LocOrDescCode|CountryCodeExcludingIndia|IncCYLA|IncBFLA|ZipCode|CarryFwdLossDetail|maxItems|Others|DepreciationDetail|DeductUs35|FullConsideration|CapgainonAssets|Total|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|PAN|BalanceCG`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|StatusOrCompanyType|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSecondary|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AudFrmPAN|AudFrmAadhaar|AadhaarCardNo|NonResOtherCompany|Aadhaar|OthersPANNotAvlblDtl|OthersPANNotAvlblDtlTotal|BusOrProfessnExp
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2023-24/General/ITR-6_2023_Main_V1.3_0.json`

- Size: **712525** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **2145**; max depth: **17**; deeply nested: **False**
- Top keys (names only): `type|minimum|exclusiveMinimum|maximum|default|$ref|additionalProperties|properties|required|allOf|description|pattern|maxLength|enum|items|minLength|multipleOf|minItems|PAN|exclusiveMaximum|Total|Others|Sch80DeductAmtDtls|CountryName|Sch80LocOrDescCode|CountryCodeExcludingIndia|OthersTotal|IncCYLA|IncBFLA|ZipCode|CarryFwdLossDetail|maxItems|AcquisitionCost|ClosingBalance|PinCode|DepreciationDetail|DeductUs35|FullConsideration|CapgainonAssets|Amount`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|configuration|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|StatusOrCompanyType|IsIfsc|RepPAN|RepAadhaar|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSecondary|AudFrmPAN|AudFrmAadhaar|BusOrgPAN|KeyPerPAN|KeyPersnAadhaar|CompPAN|ShareHolderPAN|ShareHolderAadhaar|OwnerPAN
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2023-24/General/ITR-7_2023_Main_V1.4_0.json`

- Size: **392626** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1349**; max depth: **14**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|$ref|exclusiveMinimum|default|allOf|additionalProperties|properties|required|description|maxLength|pattern|minLength|enum|items|multipleOf|minItems|CountryName|CountryCodeExcludingIndia|exclusiveMaximum|IncCYLA|ZipCode|Total|FullConsideration|PAN|CapgainonAssets|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|maxItems|StateCode|DeductSec48|CurrYearIncome|CurrYrCapGain|Address|PinCode|Name`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|StatusOrCompanyType|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSecondary|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AadhaarCardNo|BankAccountDtls|AssesseeVerPAN|ConcernIsCompany|AudFrmPAN|AudFrmAadhaar|RecordsMaintainedWithPAN|AppliedBeyondObject
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2024-25/General/ITR-1_2024_Main_V1.3.json`

- Size: **96987** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **375**; max depth: **10**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|allOf|description|default|additionalProperties|properties|required|pattern|maxLength|exclusiveMaximum|enum|minLength|items|minItems|DoneeWithPan|EmployerOrDeductorOrCollectDetl|Refund|Total|AddressDetail|DonationAmtCash|DonationAmtOtherMode|DonationAmt|EligibleDonationAmt|ITR|ITR1|CreationInfo|Form_ITR1|PersonalInfo|FilingStatus|PartA_139_8A|ITR1_IncomeDeductions|ITR1_TaxComputation|TaxPaid|PartB-ATI|Schedule80G|Schedule80GGA`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|DOB|AadhaarCardNo|BankAccountDtls|DoneeWithPan|DoneePAN|IFSCCode|DependentPan|DependentAadhaar|AssesseeVerPAN|CountryCodeMobile|MobileNo|EmailAddress|DoneeWithPanName|PANofTenant|AadhaarofTenant|BankAccountNo
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2024-25/General/ITR-2_2024_Main_V1.4.json`

- Size: **347337** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1132**; max depth: **14**; deeply nested: **False**
- Top keys (names only): `type|minimum|maximum|$ref|exclusiveMinimum|allOf|default|additionalProperties|properties|description|required|maxLength|pattern|minLength|enum|items|exclusiveMaximum|minItems|multipleOf|CountryName|CountryCodeExcludingIndia|ZipCode|IncCYLA|IncBFLA|FullConsideration|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|CarryFwdLossDetail|AssessmentYear|StateCode|PinCode|DeductSec48|CapgainonAssets|CurrYearIncome|CurrYrCapGain|CountryCode|OthNatOfInc`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|PanofStartUp|BankAccountDtls|AssesseeVerPAN|CoOwnersSNo|PAN_CoOwner|Aadhaar_CoOwner|PANofTenant
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2024-25/General/ITR-3_2024_Main_V1.3.json`

- Size: **644007** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1970**; max depth: **16**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|default|$ref|additionalProperties|properties|required|allOf|description|maxLength|pattern|minLength|enum|items|exclusiveMaximum|minItems|multipleOf|CountryName|CountryCodeExcludingIndia|ZipCode|IncCYLA|IncBFLA|Sch80DeductAmtDtls|maxItems|CarryFwdLossDetail|Sch80LocOrDescCode|CapgainonAssets|DepreciationDetail|DeductUs35|FullConsideration|Total|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|StateCode|PinCode`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AudFrmPAN|AudFrmAadhaar|NonResOtherCompany|Aadhaar|OthersPANNotAvlblDtl|OthersPANNotAvlblDtlTotal|BusOrProfessnExp
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2024-25/General/ITR-4_2024_Main_V1.3.json`

- Size: **190923** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **436**; max depth: **12**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|allOf|default|description|additionalProperties|properties|required|pattern|maxLength|enum|exclusiveMaximum|minLength|items|minItems|DoneeWithPan|Description|StateCode|Refund|Total|EmployerOrDeductorOrCollectDetl|CityOrTownOrDistrict|PinCode|NameOfBusiness|ITR|ITR4|CreationInfo|Form_ITR4|PersonalInfo|FilingStatus|PartA_139_8A|IncomeDeductions|TaxComputation|TaxPaid|PartB-ATI|Schedule80G|Schedule80GGC`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|DOB|AadhaarCardNo|RepPAN|RepAadhaar|BankAccountDtls|DoneeWithPan|DoneeWithPanName|DoneePAN|IFSCCode|DependentPan|DependentAadhaar|AssesseeVerPAN|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|PANofTenant
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2024-25/General/ITR-5_2024_Main_V1.2.json`

- Size: **996411** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1909**; max depth: **16**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|default|$ref|additionalProperties|properties|required|allOf|description|pattern|maxLength|enum|minLength|items|minItems|multipleOf|exclusiveMaximum|Sch80DeductAmtDtls|CountryName|Sch80LocOrDescCode|CountryCodeExcludingIndia|IncCYLA|IncBFLA|CarryFwdLossDetail|ZipCode|Total|maxItems|Others|DepreciationDetail|DeductUs35|FullConsideration|CapgainonAssets|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|PAN|Amount`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|StatusOrCompanyType|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSecondary|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AudFrmPAN|AudFrmAadhaar|AadhaarCardNo|NonResOtherCompany|Aadhaar|OthersPANNotAvlblDtl|OthersPANNotAvlblDtlTotal|BusOrProfessnExp
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2024-25/General/ITR-6_2024_Main_V1.2.json`

- Size: **734050** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **2216**; max depth: **17**; deeply nested: **False**
- Top keys (names only): `type|minimum|exclusiveMinimum|maximum|default|$ref|additionalProperties|properties|required|allOf|description|pattern|maxLength|enum|minLength|items|multipleOf|minItems|PAN|Total|exclusiveMaximum|Others|Sch80DeductAmtDtls|CountryName|Sch80LocOrDescCode|CountryCodeExcludingIndia|OthersTotal|IncCYLA|IncBFLA|CarryFwdLossDetail|ZipCode|maxItems|AcquisitionCost|ClosingBalance|PinCode|Amount|DepreciationDetail|DeductUs35|FullConsideration|CapgainonAssets`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|configuration|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|StatusOrCompanyType|IsIfsc|RepPAN|RepAadhaar|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSecondary|AudFrmPAN|AudFrmAadhaar|BusOrgPAN|KeyPerPAN|KeyPersnAadhaar|CompPAN|ShareHolderPAN|ShareHolderAadhaar|OwnerPAN
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2024-25/General/ITR-7_2024_Main_V1.3.json`

- Size: **404604** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1376**; max depth: **16**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|$ref|exclusiveMinimum|default|allOf|additionalProperties|properties|required|description|pattern|maxLength|minLength|enum|items|multipleOf|minItems|CountryName|CountryCodeExcludingIndia|exclusiveMaximum|IncCYLA|ZipCode|Total|FullConsideration|PAN|CapgainonAssets|BalanceCG|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|maxItems|StateCode|DeductSec48|CurrYearIncome|CurrYrCapGain|Address|PinCode|Name`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|StatusOrCompanyType|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSecondary|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AadhaarCardNo|BankAccountDtls|AssesseeVerPAN|ConcernIsCompany|AudFrmPAN|AudFrmAadhaar|RecordsMaintainedWithPAN|AppliedBeyondObject
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2025-26/General/ITR-1_2025_Main_V1.2.json`

- Size: **132750** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **437**; max depth: **10**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|default|allOf|description|additionalProperties|properties|required|pattern|maxLength|enum|minLength|items|exclusiveMaximum|minItems|DoneeWithPan|Sch80DInsDtls|LoanTknFrom|BankOrInstnName|LoanAccNoOfBankOrInstnRefNo|DateofLoan|TotalLoanAmt|LoanOutstndngAmt|TotalPayments|EmployerOrDeductorOrCollectDetl|Refund|Total|AddressDetail|DonationAmtCash|DonationAmtOtherMode|DonationAmt|EligibleDonationAmt|ITR|ITR1|CreationInfo|Form_ITR1|PartA_139_8A`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|BankAccountDtls|DoneeWithPan|DoneePAN|IFSCCode|DependentPan|DependentAadhaar|AssesseeVerPAN|CountryCodeMobile|MobileNo|EmailAddress|DoneeWithPanName|PANofTenant|AadhaarofTenant|BankAccountNo
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2025-26/General/ITR-2_2025_Main_V1.2.json`

- Size: **423773** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1273**; max depth: **14**; deeply nested: **False**
- Top keys (names only): `type|minimum|maximum|$ref|exclusiveMinimum|default|allOf|additionalProperties|properties|required|description|maxLength|pattern|minLength|enum|items|exclusiveMaximum|minItems|multipleOf|CountryName|CountryCodeExcludingIndia|ZipCode|IncCYLA|IncBFLA|FullConsideration|CapgainonAssets|BalanceCG|StclSetoff20Per|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|DeductSec48|CurrYearIncome|CurrYrCapGain|CarryFwdLossDetail|AssessmentYear|maxItems|DeductionUs54F|StateCode`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|PanofStartUp|BankAccountDtls|AssesseeVerPAN|CoOwnersSNo|PAN_CoOwner|Aadhaar_CoOwner|PANofTenant
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2025-26/General/ITR-3_2025_Main_V1.3.json`

- Size: **1108288** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **2122**; max depth: **16**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|default|additionalProperties|properties|required|allOf|description|maxLength|pattern|minLength|enum|items|exclusiveMaximum|minItems|multipleOf|maxItems|IncCYLA|IncBFLA|CapgainonAssets|CountryName|CountryCodeExcludingIndia|ZipCode|CarryFwdLossDetail|FullConsideration|Sch80DeductAmtDtls|Sch80LocOrDescCode|BalanceCG|Amount|DepreciationDetail|DeductUs35|StclSetoff20Per|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|DeductSec48`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AudFrmPAN|AudFrmAadhaar|NonResOtherCompany|Aadhaar|OthersPANNotAvlblDtl|OthersPANNotAvlblDtlTotal|BusOrProfessnExp
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2025-26/General/ITR-4_2025_Main_V1.3_0.json`

- Size: **254841** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **503**; max depth: **12**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|$ref|default|allOf|description|additionalProperties|properties|required|pattern|maxLength|enum|minLength|items|exclusiveMaximum|minItems|DoneeWithPan|LoanTknFrom|BankOrInstnName|LoanAccNoOfBankOrInstnRefNo|DateofLoan|TotalLoanAmt|LoanOutstndngAmt|Sch80DInsDtls|Description|TotalPayments|StateCode|Refund|Total|EmployerOrDeductorOrCollectDetl|CityOrTownOrDistrict|PinCode|NameOfBusiness|ITR|ITR4|CreationInfo|Form_ITR4|PartA_139_8A`
- Domain tags: tax_form_schema|tax_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|AadhaarCardNo|DOB|RepPAN|RepAadhaar|BankAccountDtls|DoneeWithPan|DoneeWithPanName|DoneePAN|IFSCCode|DependentPan|DependentAadhaar|AssesseeVerPAN|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSec|PANofTenant
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2025-26/General/ITR-5_2025_Main_V1.2.json`

- Size: **1073188** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **2000**; max depth: **16**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|exclusiveMinimum|default|$ref|additionalProperties|properties|required|allOf|description|pattern|maxLength|enum|minLength|items|minItems|multipleOf|exclusiveMaximum|maxItems|CountryName|IncCYLA|IncBFLA|CountryCodeExcludingIndia|FullConsideration|CarryFwdLossDetail|Sch80DeductAmtDtls|Sch80LocOrDescCode|ZipCode|Total|CapgainonAssets|Others|DepreciationDetail|DeductUs35|DeductSec48|BalanceCG|StclSetoff20Per|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|StatusOrCompanyType|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSecondary|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AudFrmPAN|AudFrmAadhaar|AadhaarCardNo|NonResOtherCompany|Aadhaar|OthersPANNotAvlblDtl|OthersPANNotAvlblDtlTotal|BusOrProfessnExp
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2025-26/General/ITR-6_2025_Main_V1.3.json`

- Size: **780014** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **2297**; max depth: **17**; deeply nested: **False**
- Top keys (names only): `type|minimum|maximum|exclusiveMinimum|default|$ref|additionalProperties|properties|required|allOf|description|pattern|maxLength|enum|minLength|items|multipleOf|minItems|PAN|Total|exclusiveMaximum|Others|IncCYLA|IncBFLA|CountryName|CountryCodeExcludingIndia|OthersTotal|maxItems|FullConsideration|CarryFwdLossDetail|Sch80DeductAmtDtls|Sch80LocOrDescCode|ZipCode|Amount|CapgainonAssets|AcquisitionCost|ClosingBalance|PinCode|DepreciationDetail|DeductUs35`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|configuration|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|StatusOrCompanyType|IsIfsc|RepPAN|RepAadhaar|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSecondary|AudFrmPAN|AudFrmAadhaar|BusOrgPAN|KeyPerPAN|KeyPersnAadhaar|CompPAN|ShareHolderPAN|ShareHolderAadhaar|OwnerPAN
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

### `raw/itr_downloads/2025-26/General/ITR-7_2025_Main_V1.1.json`

- Size: **460251** bytes
- Valid JSON: **True**
- Top-level type: **Object**
- Unique keys observed: **1448**; max depth: **16**; deeply nested: **False**
- Top keys (names only): `type|maximum|minimum|$ref|exclusiveMinimum|default|allOf|additionalProperties|properties|required|description|pattern|maxLength|minLength|enum|items|multipleOf|minItems|IncCYLA|FullConsideration|CountryName|CountryCodeExcludingIndia|exclusiveMaximum|ZipCode|maxItems|BalanceCG|Total|CapgainonAssets|DeductSec48|StclSetoff20Per|StclSetoff30Per|StclSetoffAppRate|StclSetoffDTAARate|StclSetoff15Per|PAN|CurrYearIncome|CurrYrCapGain|FullValueConsdRecvUnqshr|FairMrktValueUnqshr|FullValueConsdSec50CA`
- Domain tags: tax_form_schema|tax_information|audit_information|accounting_records|index_manifest|document_metadata|json_schema_pattern
- Standalone vs pointer: **standalone_schema_knowledge**
- PDF references (basenames only): none detected in sampled strings
- Other file refs (basenames): none detected
- Sensitive-looking key names: PAN|StatusOrCompanyType|CountryCodeMobile|MobileNo|CountryCodeMobileNoSec|MobileNoSec|EmailAddress|EmailAddressSecondary|RepPAN|RepAadhaar|NameOfCompany|CompanyType|AadhaarCardNo|BankAccountDtls|AssesseeVerPAN|ConcernIsCompany|AudFrmPAN|AudFrmAadhaar|RecordsMaintainedWithPAN|AppliedBeyondObject
- Classification: **`KNOWLEDGE_DATA`**
- Notes: filename_suggests_ITR_eFiling_main_schema; sensitive_key_names_detected_values_not_exported; schema_keys=$schema,properties,definitions,items,required,allOf,type,enum

## 4. Potential usefulness for accounting RAG

- These schemas describe **ITR form field structure** (types, required fields, nested sections).
- They can help answer questions about *what fields exist on ITR-1…ITR-7* for a given AY, if descriptions/enums are present in the schema.
- They are **not** substitutes for firm invoices, audit reports, or filled returns.
- Nearby PDF instruction/validation docs already indexed likely cover most natural-language tax guidance; schemas add structured field inventory.
- Duplicate versioning across years (2021–2026) means high overlap — ingest would need versioning by AY.

## 5. Recommendation: is JSON ingestion necessary?

**Not necessary for MVP firm-document RAG.** Prefer keeping PDF instructions/rules as the primary knowledge source.

Consider JSON schema ingestion **only if** product requirements include:
1. Field-level ITR schema Q&A ("Is Schedule CG required on ITR-2?"), or
2. Validation/tooling that needs schema graph in the index.

If pursued later: add a dedicated JSON-schema chunker (property path + description), register as allowlisted non-PDF, and version by assessment year. Do **not** treat schemas as free-text PDF chunks.

## 6. Risks and limitations

- Assessment sampled nested strings for reference detection; very deep/rare branches may be under-sampled.
- Sensitive key *names* may appear in schemas (e.g. PAN-related field labels); **values were not exported**.
- Classification is heuristic from keys/filename; no execution of JSON content.
- No comparison against registered PDF content for semantic overlap (out of scope).
- Large/deep schemas may be expensive to embed if naively chunked later.

## 7. Artifacts

- `D:\workspace\CA_AGENT\reports\A15_json_assessment.csv`
- `D:\workspace\CA_AGENT\reports\A15_json_assessment.md`

No registration, parsing pipeline changes, PostgreSQL writes, or Qdrant writes were performed.
