package com.elnora.answerbook;

import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertThrows;

import android.content.Context;
import android.net.Uri;

import androidx.core.content.FileProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

/** The installer can only be handed the downloaded update, and nothing else. */
@RunWith(AndroidJUnit4.class)
public class UpdateFileSharingTest {

    private final Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();

    private Uri share(File file) {
        return FileProvider.getUriForFile(context, context.getPackageName() + ".fileprovider", file);
    }

    @Test
    public void theDownloadedUpdateCanBeShared() throws Exception {
        File folder = new File(context.getCacheDir(), "update");
        assertNotNull(folder.isDirectory() || folder.mkdirs() ? folder : null);
        File apk = new File(folder, "elnora.apk");
        try (OutputStream out = new FileOutputStream(apk)) {
            out.write(1);
        }
        try (InputStream in = context.getContentResolver().openInputStream(share(apk))) {
            assertNotNull(in);
        }
    }

    @Test
    public void otherPrivateFilesCannotBeShared() {
        assertThrows(IllegalArgumentException.class, () -> share(new File(context.getCacheDir(), "other.apk")));
        assertThrows(IllegalArgumentException.class, () -> share(new File(context.getFilesDir(), "data")));
    }
}
