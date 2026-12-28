package io.github.juhjuhx.mnemedock.internalqa;

/** QR coordinates are numeric only. No arbitrary hosts, ports, redirects or DNS. */
final class Endpoint {
    static boolean privateV4(String ip) {
        if(ip==null || ip.length()>15)return false;
        String[] fields=ip.split("\\.",-1);
        if(fields.length!=4)return false;
        for(String f:fields) {
            if(!f.matches("0|[1-9][0-9]{0,2}") || Integer.parseInt(f)>255)return false;
        }
        int a=Integer.parseInt(fields[0]), b=Integer.parseInt(fields[1]);
        return a==10 || (a==172 && b>=16 && b<=31) || (a==192 && b==168);
    }

    static boolean accepts(String qr) {
        if(qr==null || qr.length()>140)return false;
        if(qr.matches("MD[12]:[a-f0-9]{64}:[a-f0-9]{48}"))return true;
        String[] parts=qr.split(":",-1);
        return parts.length==4 && parts[0].equals("MD3") && privateV4(parts[1])
            && parts[2].matches("[a-f0-9]{64}") && parts[3].matches("[a-f0-9]{48}");
    }

    static String host(String[] device) {
        if(device.length==4 && device[2].equals("MD3") && privateV4(device[3]))return device[3];
        if(device.length==2 || (device.length==3 && device[2].matches("MD[12]")))return "127.0.0.1";
        throw new SecurityException();
    }

    static boolean writable(String[] device) {
        return (device.length==3 && device[2].equals("MD2")) ||
            (device.length==4 && device[2].equals("MD3") && privateV4(device[3]));
    }
}
