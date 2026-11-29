package io.github.isxlan0.miappxspace;

import java.util.Map;

/** An explicit ASK is a value, not an absent preference falling back to an old default. */
final class ResolverDefaults {
    static final int ASK=-1;
    static final int CUSTOM=-2;
    static boolean hasOverrides(Map<String,?> values,String pkg){
        Object global=values.get(pkg+"|*");if(!(global instanceof Integer))global=ASK;
        for(Map.Entry<String,?> entry:values.entrySet())
            if(entry.getKey().startsWith(pkg+"|")&&!entry.getKey().equals(pkg+"|*")&&!global.equals(entry.getValue()))return true;
        return false;
    }
    static int selected(Map<String,?> values,String pkg,String key,int stockAsk,int[] installed){
        Object value=values.containsKey(pkg+"|"+key)?values.get(pkg+"|"+key):values.get(pkg+"|*");
        int user=value instanceof Integer?(Integer)value:stockAsk==1?0:stockAsk==2?999:ASK;
        for(int id:installed)if(id==user)return user;
        return ASK;
    }
}
