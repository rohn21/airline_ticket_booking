import React, { createContext, useContext, useEffect, useState, useCallback } from 'react';
import { authApi, tokenStorage } from '../lib/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadProfile = useCallback(async () => {
    const token = tokenStorage.getAccess();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const profile = await authApi.getProfile();
      setUser(profile);
    } catch {
      tokenStorage.clear();
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  const login = async ({ email, password }) => {
    const data = await authApi.login({ email, password });
    tokenStorage.setTokens({
      access: data.access || data.access_token,
      refresh: data.refresh || data.refresh_token,
    });
    await loadProfile();
    return data;
  };

  const register = async ({ email, first_name, last_name, password1, password2 }) => {
    const data = await authApi.register({
      email,
      first_name,
      last_name,
      password1,
      password2,
    });
    if (data.access || data.access_token) {
      tokenStorage.setTokens({
        access: data.access || data.access_token,
        refresh: data.refresh || data.refresh_token,
      });
      await loadProfile();
    }
    return data;
  };

  const logout = async () => {
    try {
      await authApi.logout();
    } catch {
      // Ignore network/token errors on logout
    }
    tokenStorage.clear();
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isAuthenticated: Boolean(user),
        login,
        register,
        logout,
        refreshProfile: loadProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
