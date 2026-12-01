package com.android.commands.monkey.events.base;

import android.app.IActivityManager;
import android.view.IWindowManager;
import com.android.commands.monkey.events.MonkeyEvent;
import java.lang.reflect.Method;

public class MonkeyRotationEvent extends MonkeyEvent {
    public final int mRotationDegree;
    public final boolean mPersist;

    public MonkeyRotationEvent(int degree, boolean persist) {
        super(MonkeyEvent.EVENT_TYPE_ROTATION);
        this.mRotationDegree = degree;
        this.mPersist = persist;
    }

    @Override
    public int injectEvent(IWindowManager iwm, IActivityManager iam, int verbose) {
        if (verbose > 0) {
            System.out.println(":Sending rotation degree=" + this.mRotationDegree + ", persist=" + this.mPersist);
        }
        if (iwm != null) {
            try {
                invokeFreezeRotation(iwm, this.mRotationDegree);
                if (!this.mPersist) {
                    invokeThawRotation(iwm);
                }
            } catch (Throwable ignored) {
                // Gracefully ignore hidden API restrictions or signature changes on newer Android versions
            }
        }
        return MonkeyEvent.INJECT_SUCCESS;
    }

    private static void invokeFreezeRotation(IWindowManager iwm, int degree) throws Exception {
        Class<?> cls = iwm.getClass();
        try {
            Method m2 = cls.getMethod("freezeRotation", int.class, String.class);
            m2.invoke(iwm, degree, "monkeyhub");
            return;
        } catch (NoSuchMethodException ignored) {
        }
        Method m1 = cls.getMethod("freezeRotation", int.class);
        m1.invoke(iwm, degree);
    }

    private static void invokeThawRotation(IWindowManager iwm) throws Exception {
        Class<?> cls = iwm.getClass();
        try {
            Method m1 = cls.getMethod("thawRotation", String.class);
            m1.invoke(iwm, "monkeyhub");
            return;
        } catch (NoSuchMethodException ignored) {
        }
        Method m0 = cls.getMethod("thawRotation");
        m0.invoke(iwm);
    }
}
