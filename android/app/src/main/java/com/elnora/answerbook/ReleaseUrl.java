package com.elnora.answerbook;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Locale;

/** Decides whether a download address really is one of Elnora's own release files. */
final class ReleaseUrl {

    private static final String PATH = "/GrollynTroll/Elnora/releases/download/";

    private ReleaseUrl() {}

    static boolean isOfficial(String url) {
        if (url == null) return false;
        try {
            URI uri = new URI(url);
            String path = uri.getRawPath();
            return "https".equalsIgnoreCase(uri.getScheme())
                && "github.com".equalsIgnoreCase(uri.getRawAuthority())
                && path != null
                && path.regionMatches(true, 0, PATH, 0, PATH.length())
                // Dot segments, plain or encoded, could walk out of the release folder.
                && !path.contains("..")
                && !path.toLowerCase(Locale.ROOT).contains("%2e");
        } catch (URISyntaxException e) {
            return false;
        }
    }
}
