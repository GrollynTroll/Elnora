package com.elnora.answerbook;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class ReleaseUrlTest {

    private static final String GOOD = "https://github.com/GrollynTroll/Elnora/releases/download/build-100215/Elnor-v1.0.13.apk";

    @Test
    public void acceptsAReleaseAsset() {
        assertTrue(ReleaseUrl.isOfficial(GOOD));
    }

    @Test
    public void rejectsEverythingElse() {
        String[] bad = {
            null,
            "",
            GOOD.replace("https:", "http:"),
            GOOD.replace("github.com", "github.com.example.org"),
            GOOD.replace("github.com", "user@github.com"),
            GOOD.replace("github.com", "github.com:8443"),
            GOOD.replace("GrollynTroll", "someone-else"),
            "https://github.com/GrollynTroll/Elnora/releases/download/../../../../other/repo/releases/download/x/a.apk",
            "https://github.com/GrollynTroll/Elnora/releases/download/%2e%2e/%2E%2E/a.apk",
            "https://github.com/GrollynTroll/Elnora/releases/download/x\\..\\a.apk",
        };
        for (String url : bad) assertFalse(String.valueOf(url), ReleaseUrl.isOfficial(url));
    }
}
