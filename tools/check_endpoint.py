"""Run the production QR parser in a JVM. No Android permissions or network required."""
from pathlib import Path
import subprocess
import tempfile

test = """
package io.github.juhjuhx.mnemedock.internalqa;
public class Test {
    public static void main(String[] argv) {
        String tail=":"+ "a".repeat(64)+":"+"b".repeat(48);
        for(String ip:new String[]{"10.0.2.2","192.168.1.7","172.16.0.1","172.31.255.8"}) {
            assert Endpoint.accepts("MD3:"+ip+tail);
            String[] saved={"a","b","MD3",ip};
            assert Endpoint.host(saved).equals(ip) && Endpoint.writable(saved);
        }
        for(String host:new String[]{"127.0.0.1","10.0.0.01","169.254.169.254","0.0.0.0",
            "172.32.0.1","192.169.2.3","10.4.1.256","8.8.8.8","10.4.1.2:22","mac.local",
            "10.1.1.1@host","10.1.1.1/","10.1.1.1?","::1","[::1]","10.2.3","0x0a.1.1.1"}) {
            assert !Endpoint.accepts("MD3:"+host+tail);
            try { Endpoint.host(new String[]{"a","b","MD3",host}); throw new AssertionError(); }
            catch(SecurityException expected){}
        }
        assert !Endpoint.accepts("MD3:192.168.1.1"+tail+"a");
        assert !Endpoint.accepts("MD3"+tail);
        assert Endpoint.accepts("MD2"+tail);
        assert Endpoint.host(new String[]{"a","b","MD2"}).equals("127.0.0.1");
        assert !Endpoint.writable(new String[]{"a","b","MD1"});
        System.out.println("Private QR, parser rejection, sealed endpoint and legacy scope PASS");
    }
}
"""
with tempfile.TemporaryDirectory() as d:
    source=Path(d)/'Test.java'
    source.write_text(test)
    subprocess.run(['javac','--release','11','-d',d,'app/android/Endpoint.java',source],check=True)
    subprocess.run(['java','-ea','-cp',d,'io.github.juhjuhx.mnemedock.internalqa.Test'],check=True)
