# Credential core model

Canonical JSONDEFS, YAMLDEFS and XMLDEFS credential definitions, their publication
metadata, and the Java/Python DataObject and SmartDataObject model generated from
those definitions. The public schema identities, resource paths, Java packages
and Python namespaces remain unchanged.

The artifact exports the General DataObject API, SmartDataObject API and common
SDO implementation via `product_api`. It is independent of the credential
service interfaces in `../intf`; those interfaces depend on this model.

Generated Java and Python sources belong to `src/product/java.gen` and
`src/product/python.gen`. Use the shared bootstrap to regenerate them; never
edit them manually. Model and schema parity tests live here (TestNG and pytest).
