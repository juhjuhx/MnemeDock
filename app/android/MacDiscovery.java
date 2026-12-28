package io.github.juhjuhx.mnemedock.internalqa;

import android.content.Context;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** A bounded Bonjour lookup on the existing IO worker. Answers are untrusted locators. */
final class MacDiscovery {
    @SuppressWarnings("deprecation")
    static String find(Context context,String pin) throws InterruptedException {
        NsdManager manager=context.getSystemService(NsdManager.class);
        if(manager==null)return null;
        CountDownLatch done=new CountDownLatch(1);
        AtomicReference<String> result=new AtomicReference<>();
        NsdManager.DiscoveryListener listener=new NsdManager.DiscoveryListener() {
            public void onStartDiscoveryFailed(String type,int code){done.countDown();}
            public void onStopDiscoveryFailed(String type,int code){}
            public void onDiscoveryStarted(String type){}
            public void onDiscoveryStopped(String type){}
            public void onServiceLost(NsdServiceInfo info){}
            public void onServiceFound(NsdServiceInfo info){
                if(!info.getServiceName().equals("MD-"+pin.substring(0,16)) || done.getCount()==0)return;
                try {
                    manager.resolveService(info,new NsdManager.ResolveListener() {
                        public void onResolveFailed(NsdServiceInfo info,int code){}
                        public void onServiceResolved(NsdServiceInfo resolved) {
                            if(resolved.getPort()!=19436 || resolved.getHost()==null)return;
                            String ip=resolved.getHost().getHostAddress();
                            if(Endpoint.privateV4(ip)){result.set(ip); done.countDown();}
                        }
                    });
                } catch(RuntimeException unavailable){done.countDown();}
            }
        };
        try {
            manager.discoverServices("_mnemedock._tcp",NsdManager.PROTOCOL_DNS_SD,listener);
            done.await(4,TimeUnit.SECONDS);
            return result.get();
        } catch(RuntimeException unavailable){return null;}
        finally {
            done.countDown();
            try {manager.stopServiceDiscovery(listener);} catch(RuntimeException ignored){}
        }
    }
}
