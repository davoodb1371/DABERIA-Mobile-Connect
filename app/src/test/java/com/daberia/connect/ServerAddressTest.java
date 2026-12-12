package com.daberia.connect;

import org.junit.Test;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.fail;

public class ServerAddressTest {
    @Test public void normalizesLanIp() {
        assertEquals("https://192.168.1.20", ServerAddress.normalize("  https://192.168.1.20/  "));
    }

    @Test public void acceptsInternalDnsAndPort() {
        assertEquals("https://daberia.company.test:8443",
                ServerAddress.normalize("https://DABERIA.company.test:8443"));
    }


    @Test public void acceptsPersonalOrCloudHostWithCustomPort() {
        assertEquals("https://my-home-daberia.example:9443",
                ServerAddress.normalize("https://MY-HOME-DABERIA.example:9443/"));
        assertEquals("https://daberia.example.net",
                ServerAddress.normalize("https://daberia.example.net"));
    }

    @Test public void rejectsCleartextHttp() {
        assertInvalid("http://192.168.1.20");
    }

    @Test public void rejectsPhoneLoopback() {
        assertInvalid("https://127.0.0.1");
        assertInvalid("https://localhost");
    }

    @Test public void normalizesDefaultHttpsPort() {
        assertEquals("https://daberia.company.test", ServerAddress.normalize("https://daberia.company.test:443/"));
    }

    @Test public void acceptsIpv6Address() {
        assertEquals("https://[2001:db8::20]:8443",
                ServerAddress.normalize("https://[2001:db8::20]:8443/"));
    }

    @Test public void rejectsPathsCredentialsQueriesAndFragments() {
        assertInvalid("https://192.168.1.20/workflow");
        assertInvalid("https://admin:secret@192.168.1.20");
        assertInvalid("https://192.168.1.20/?token=secret");
        assertInvalid("https://192.168.1.20/#admin");
    }

    @Test public void rejectsUnspecifiedAndInvalidPorts() {
        assertInvalid("https://0.0.0.0");
        assertInvalid("https://192.168.1.20:65536");
    }

    @Test public void rejectsBlankAddress() {
        assertInvalid("  ");
    }

    private void assertInvalid(String value) {
        try {
            ServerAddress.normalize(value);
            fail("Expected invalid URL: " + value);
        } catch (IllegalArgumentException expected) {
            // Expected validation failure.
        }
    }
}
