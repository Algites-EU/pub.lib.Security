package eu.algites.lib.security.credentials.core;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.networknt.schema.JsonMetaSchema;
import com.networknt.schema.JsonSchema;
import com.networknt.schema.JsonSchemaFactory;
import com.networknt.schema.SpecVersion;
import java.io.StringReader;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import javax.xml.XMLConstants;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.transform.stream.StreamSource;
import javax.xml.validation.Schema;
import javax.xml.validation.SchemaFactory;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathFactory;
import org.testng.Assert;
import org.testng.annotations.DataProvider;
import org.testng.annotations.Test;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

/** Counterparts of the Python JSON/YAML/XSD Choice and cardinality validation tests. */
public final class AItcCredentialSchemaParityTest {
    private static final String ROOT = "/eu/algites/lib/security/credentials/core/";
    private static final String PROFILES_NS = "https://defs.dev.algites.eu/api/xmldefs/eu/algites/lib/security/credentials/core/credential-profiles_1.xsd";
    private static final String DOCUMENT_NS = "https://defs.dev.algites.eu/api/xmldefs/eu/algites/lib/security/credentials/core/credential-document_1.xsd";
    private static final ObjectMapper MAPPER = new ObjectMapper();

    @DataProvider(name = "schemaFormats")
    public Object[][] schemaFormats() { return new Object[][] {{"jsondef"}, {"yamldef"}}; }

    private static JsonNode json(String aName, String aFormat) throws Exception {
        try (var locInput = AItcCredentialSchemaParityTest.class.getResourceAsStream(
                ROOT + aName + "_1." + aFormat + ".schema.json")) {
            Assert.assertNotNull(locInput, "Schema resource is missing");
            return MAPPER.readTree(locInput);
        }
    }

    private static JsonSchema validator(JsonNode aSchema) {
        var locDialect = JsonMetaSchema.builder(aSchema.path("$schema").asText(), JsonMetaSchema.getV202012()).build();
        return JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012,
                aBuilder -> aBuilder.addMetaSchema(locDialect)).getSchema(aSchema);
    }

    private static org.w3c.dom.Document xml(String aName) throws Exception {
        var locFactory = DocumentBuilderFactory.newInstance();
        locFactory.setNamespaceAware(true);
        try (var locInput = AItcCredentialSchemaParityTest.class.getResourceAsStream(ROOT + aName + "_1.xsd")) {
            Assert.assertNotNull(locInput);
            return locFactory.newDocumentBuilder().parse(locInput);
        }
    }

    private static NodeList nodes(org.w3c.dom.Document aDocument, String aPath) throws Exception {
        return (NodeList) XPathFactory.newInstance().newXPath().evaluate(aPath, aDocument, XPathConstants.NODESET);
    }

    private static Schema xsd(String aName) throws Exception {
        var locUrl = AItcCredentialSchemaParityTest.class.getResource(ROOT + aName + "_1.xsd");
        Assert.assertNotNull(locUrl);
        return SchemaFactory.newInstance(XMLConstants.W3C_XML_SCHEMA_NS_URI).newSchema(locUrl);
    }

    private static boolean validXml(Schema aSchema, String aDocument) throws Exception {
        try {
            aSchema.newValidator().validate(new StreamSource(new StringReader(aDocument)));
            return true;
        } catch (org.xml.sax.SAXException locInvalid) { return false; }
    }

    private static String profilesXml(String aEntries) {
        return "<CredentialProfiles xmlns=\"" + PROFILES_NS + "\"><Profile Id=\"development\"><Configuration>"
                + aEntries + "</Configuration></Profile></CredentialProfiles>";
    }

    @Test(dataProvider = "schemaFormats")
    public void choiceDefinitionsAndActualValidation(String aFormat) throws Exception {
        var locSchema = json("credential-profiles", aFormat);
        var locMetaValidator = JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012,
                aBuilder -> aBuilder.schemaMappers(aMappers -> aMappers.mapPrefix(
                        "https://json-schema.org/draft/2020-12/", "classpath:draft/2020-12/")))
                .getSchema(java.net.URI.create("https://json-schema.org/draft/2020-12/schema"));
        Assert.assertTrue(locMetaValidator.validate(locSchema).isEmpty(), "Schema must itself satisfy draft 2020-12");
        var locChoice = locSchema.path("$defs").path("ConfigurationValueType");
        Assert.assertTrue(locChoice.path("x-algites-defscodegen-choice").asBoolean());
        Assert.assertEquals(locChoice.path("type").asText(), "object");
        Assert.assertEquals(locChoice.path("minProperties").asInt(), 1);
        Assert.assertEquals(locChoice.path("maxProperties").asInt(), 1);
        Assert.assertFalse(locChoice.path("additionalProperties").asBoolean(true));
        var locProperties = locChoice.path("properties");
        var locNames = new HashSet<String>();
        locProperties.fieldNames().forEachRemaining(locNames::add);
        Assert.assertEquals(locNames, Set.of("StringValue", "IntegerValue", "BooleanValue"));
        Assert.assertEquals(locProperties.path("StringValue").path("type").asText(), "string");
        Assert.assertEquals(locProperties.path("IntegerValue").path("type").asText(), "integer");
        Assert.assertEquals(locProperties.path("BooleanValue").path("type").asText(), "boolean");
        var locValidator = validator(locSchema);
        String locPrefix = "{\"Profile\":[{\"Id\":\"development\",\"Configuration\":{\"Entry\":[";
        String locSuffix = "]}}]}";
        Assert.assertTrue(locValidator.validate(MAPPER.readTree(locPrefix
                + "{\"Name\":\"server\",\"Choice\":{\"StringValue\":\"localhost\"}},"
                + "{\"Name\":\"timeout\",\"Choice\":{\"IntegerValue\":30}},"
                + "{\"Name\":\"enabled\",\"Choice\":{\"BooleanValue\":true}}" + locSuffix)).isEmpty());
        for (String locEntry : List.of("{\"Name\":\"timeout\"}",
                "{\"Name\":\"timeout\",\"Choice\":{\"IntegerValue\":\"30\"}}",
                "{\"Name\":\"timeout\",\"Choice\":{\"IntegerValue\":30,\"BooleanValue\":true}}",
                "{\"Choice\":{\"IntegerValue\":30}}")) {
            Assert.assertFalse(locValidator.validate(MAPPER.readTree(locPrefix + locEntry + locSuffix)).isEmpty(), locEntry);
        }
    }

    @Test
    public void xmlChoiceTypesKeysAndActualValidation() throws Exception {
        var locTree = xml("credential-profiles");
        var locValues = nodes(locTree, "//*[local-name()='complexType' and @name='ConfigurationValueType']/*[local-name()='choice']/*[local-name()='element']");
        var locNames = new ArrayList<String>();
        var locTypes = new ArrayList<String>();
        for (int locIndex = 0; locIndex < locValues.getLength(); locIndex++) {
            var locElement = (Element) locValues.item(locIndex);
            locNames.add(locElement.getAttribute("name"));
            locTypes.add(locElement.getAttribute("type"));
        }
        Assert.assertEquals(locNames, List.of("StringValue", "IntegerValue", "BooleanValue"));
        Assert.assertEquals(locTypes, List.of("xs:string", "xs:integer", "xs:boolean"));
        var locKeys = nodes(locTree, "//*[local-name()='key' and @name='ConfigurationEntryByName']/*[local-name()='field']");
        Assert.assertEquals(locKeys.getLength(), 1);
        Assert.assertEquals(((Element) locKeys.item(0)).getAttribute("xpath"), "@Name");
        var locValidator = xsd("credential-profiles");
        String locString = "<Entry Name=\"server\"><Choice><StringValue>localhost</StringValue></Choice></Entry>";
        Assert.assertTrue(validXml(locValidator, profilesXml(locString
                + "<Entry Name=\"timeout\"><Choice><IntegerValue>30</IntegerValue></Choice></Entry>"
                + "<Entry Name=\"enabled\"><Choice><BooleanValue>true</BooleanValue></Choice></Entry>")));
        Assert.assertFalse(validXml(locValidator, profilesXml(locString
                + "<Entry Name=\"server\"><Choice><BooleanValue>true</BooleanValue></Choice></Entry>")));
        Assert.assertFalse(validXml(locValidator, profilesXml(
                "<Entry Name=\"timeout\"><Choice><IntegerValue>not-a-number</IntegerValue></Choice></Entry>")));
        Assert.assertFalse(validXml(locValidator, profilesXml(
                "<Entry Name=\"timeout\"><Choice><StringValue>a</StringValue><BooleanValue>true</BooleanValue></Choice></Entry>")));
    }

    @Test
    public void credentialTypesAreOptionalButNotRepeating() throws Exception {
        var locTree = xml("credential-document");
        var locTypes = nodes(locTree, "//*[local-name()='complexType' and @name='ProfileType']/*[local-name()='all']/*[local-name()='element']");
        var locNames = new ArrayList<String>();
        for (int locIndex = 0; locIndex < locTypes.getLength(); locIndex++) {
            var locElement = (Element) locTypes.item(locIndex);
            locNames.add(locElement.getAttribute("name"));
            Assert.assertEquals(locElement.getAttribute("minOccurs"), "0");
            Assert.assertEquals(locElement.getAttribute("maxOccurs"), "1");
        }
        Assert.assertEquals(locNames, List.of("Basic", "Bearer", "ApiKey", "Certificate"));
        var locId = nodes(locTree, "//*[local-name()='complexType' and @name='ProfileType']/*[local-name()='attribute']");
        Assert.assertEquals(((Element) locId.item(0)).getAttribute("name"), "Id");
    }

    @Test
    public void actualXsdAllowsDistinctCredentialTypesAndRejectsDuplicates() throws Exception {
        var locSchema = xsd("credential-document");
        String locBasic = "<Basic><Username><Source>direct_value</Source><Value>a</Value></Username>"
                + "<Password><Source>direct_value</Source><Value>b</Value></Password></Basic>";
        String locBearer = "<Bearer><Token><Source>direct_value</Source><Value>t</Value></Token></Bearer>";
        String locPrefix = "<CredentialDocument xmlns=\"" + DOCUMENT_NS + "\"><Profile Id=\"main\">";
        String locSuffix = "</Profile></CredentialDocument>";
        for (String locContent : List.of(locBasic, locBearer + locBasic, locBasic + locBearer))
            Assert.assertTrue(validXml(locSchema, locPrefix + locContent + locSuffix));
        Assert.assertFalse(validXml(locSchema, locPrefix + locBasic + locBasic + locSuffix));
    }

    @Test
    public void profileVariantsMatchAcrossJsonYamlAndXmlContracts() throws Exception {
        var locJson = (ObjectNode) json("credential-document", "jsondef");
        var locYaml = (ObjectNode) json("credential-document", "yamldef");
        Assert.assertTrue(locJson.path("$id").asText().contains("/api/jsondefs/"));
        Assert.assertTrue(locYaml.path("$id").asText().contains("/api/yamldefs/"));
        var locJsonComparable = locJson.deepCopy(); locJsonComparable.remove(List.of("$id", "title"));
        var locYamlComparable = locYaml.deepCopy(); locYamlComparable.remove(List.of("$id", "title"));
        Assert.assertEquals(locJsonComparable, locYamlComparable);
        Assert.assertEquals(locJson.path("$ref").asText(), "#/$defs/CredentialDocument");
        Assert.assertEquals(locJson.path("x-algites-schema-id").asText(), "eu.algites.lib.security.credentials.core.credential-document");
        Assert.assertFalse(locJson.has("x-algites-defscodegen-root-type-name"));
        var locDocument = locJson.path("$defs").path("CredentialDocument");
        Assert.assertEquals(locDocument.path("type").asText(), "object");
        Assert.assertFalse(locDocument.path("additionalProperties").asBoolean(true));
        var locNames = new ArrayList<String>(); locDocument.path("properties").fieldNames().forEachRemaining(locNames::add);
        Assert.assertEquals(locNames, List.of("$schema", "Profile"));
        Assert.assertEquals(locDocument.path("properties").path("Profile").path("items").path("$ref").asText(), "#/$defs/ProfileType");
        credentialTypesAreOptionalButNotRepeating();
    }
}
